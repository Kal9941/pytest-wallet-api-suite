"""Attack the running stack with OWASP ZAP, starting from the requests of the Newman smoke.

ZAP does not know what a valid transfer looks like. Given only the OpenAPI document, its attacks
stop at the validation. So the smoke runs through ZAP's proxy first, and ZAP attacks what it saw.

Only for the local Compose stack, started with ``security/compose.yml``.
"""

import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any
from urllib.error import URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import ProxyHandler, build_opener

from accepted import ACCEPTED
from gate import Alert, answers, operation_of, operations, reasons, table
from minimums import MINIMUMS

HERE = Path(__file__).parent
RESULTS = HERE / "results"
IMAGE = (
    "ghcr.io/zaproxy/zaproxy@sha256:"
    "d0fa70b1d435b883ed66ab97f8b50a5406dc75e9fbaeef80a8884293c8f9437c"  # 2.17.1
)
CONTAINER = "wallet-zap"
ZAP = "http://127.0.0.1:8090"
TARGET = "http://api:8000"  # as ZAP sees it, inside the Compose network
SCHEMA = "http://127.0.0.1:8000/openapi.json"
HEALTH = "http://127.0.0.1:8000/health"
START_DEADLINE = 60
SCAN_DEADLINE = 240
RULES_OFF = {
    "40043": "Log4Shell needs a callback server on the internet, and there is no Java here",
    "40026": "opens each address in a browser to look for DOM scripting: the API answers JSON",
    "90034": "asks for the metadata address of a cloud provider: there is none here",
    "10104": "repeats each request with other user agents: the API never reads that header",
}
# ZAP's flags for the parts of a request. It leaves the path out, and with it every {key} and {id}.
QUERY, BODY, PATH = 1, 2, 16
ATTACKED_PARTS = QUERY | BODY | PATH
COLLECTION = [
    "newman@6",
    "run",
    "postman/wallet-smoke.postman_collection.json",
    "--environment",
    "postman/local.postman_environment.json",
    "--env-var",
    f"baseUrl={TARGET}",
    "--env-var",
    "scan=1",
]
# ZAP is on this machine: a proxy of the environment must not be asked.
_open = build_opener(ProxyHandler({})).open


class ScanError(Exception):
    """The scan itself did not work, so it says nothing about the API."""


def run(*command: str, env: dict[str, str] | None = None) -> str:
    done = subprocess.run(  # noqa: S603 - fixed commands
        command, cwd=HERE.parent, env=env, capture_output=True, text=True, encoding="utf-8"
    )
    if done.returncode:
        raise ScanError(f"{' '.join(command[:4])} failed:\n{done.stdout}{done.stderr}")
    return done.stdout


def zap(call: str, **parameters: str) -> dict[str, Any]:
    with _open(f"{ZAP}/JSON/{call}/?{urlencode(parameters)}", timeout=30) as answer:
        data: dict[str, Any] = json.load(answer)
    return data


def wait_for(done: str, call: str, view: str, deadline: float, **parameters: str) -> None:
    """Until ZAP answers ``done`` for ``view``; a scan cut short did not check everything."""
    until = time.monotonic() + deadline
    while time.monotonic() < until:
        if zap(call, **parameters)[view] == done:
            return
        time.sleep(1)
    raise ScanError(f"{call} did not finish in {deadline:.0f} s")


def launch() -> None:
    api = run("docker", "compose", "ps", "--quiet", "api").strip()
    if not api:
        raise ScanError("the Compose stack is not running")
    networks = json.loads(
        run("docker", "inspect", api, "--format", "{{json .NetworkSettings.Networks}}")
    )
    run(
        *("docker", "run", "--rm", "--detach", "--name", CONTAINER),
        *("--network", next(iter(networks)), "--publish", "127.0.0.1:8090:8090"),
        *("--volume", f"{HERE}:/scan:ro", IMAGE),
        *("zap.sh", "-daemon", "-silent", "-host", "0.0.0.0", "-port", "8090"),  # noqa: S104
        *("-config", "api.disablekey=true"),
        *("-config", "api.addrs.addr.name=.*", "-config", "api.addrs.addr.regex=true"),
    )


def prepare() -> None:
    until = time.monotonic() + START_DEADLINE
    while True:
        try:
            zap("core/view/version")
            break
        except (URLError, OSError) as error:
            if time.monotonic() > until:
                raise ScanError(f"ZAP did not start in {START_DEADLINE} s") from error
            time.sleep(1)
    zap(
        "script/action/load",
        scriptName="fresh_key",
        scriptType="httpsender",
        scriptEngine="ECMAScript : Graal.js",
        fileName="/scan/fresh_key.js",
    )
    zap("script/action/enable", scriptName="fresh_key")
    zap("ascan/action/disableScanners", ids=",".join(RULES_OFF))
    zap("ascan/action/setOptionTargetParamsInjectable", Integer=str(ATTACKED_PARTS))


def seed() -> None:
    npx = shutil.which("npx")
    if npx is None:
        raise ScanError("npx not found: Node.js runs the Newman smoke")
    run(npx, "--yes", *COLLECTION, env=os.environ | {"HTTP_PROXY": ZAP, "NO_PROXY": ""})


def attack() -> None:
    scan = zap("ascan/action/scan", url=TARGET, recurse="true")["scan"]
    wait_for("100", "ascan/view/status", "status", SCAN_DEADLINE, scanId=scan)
    wait_for("0", "pscan/view/recordsToScan", "recordsToScan", 30)
    scripts = {s["name"]: s for s in zap("script/view/listScripts")["listScripts"]}
    if scripts["fresh_key"]["enabled"] != "true" or scripts["fresh_key"]["error"] != "false":
        raise ScanError("ZAP turned fresh_key.js off: the attacks reused one Idempotency-Key")
    skipped = [
        name
        for host in zap("ascan/view/scanProgress", scanId=scan)["scanProgress"]
        if isinstance(host, dict)
        for name, _, _, status, *_ in (rule["Plugin"] for rule in host["HostProcess"])
        if status != "Complete"
    ]
    if skipped:
        raise ScanError(f"rules that did not finish: {', '.join(skipped)}")
    with _open(HEALTH, timeout=10):  # an API that died late leaves no line in its log
        pass


def main() -> int:
    shutil.rmtree(RESULTS, ignore_errors=True)  # a failed scan must not leave the last report
    RESULTS.mkdir()
    started = time.time()
    with _open(SCHEMA, timeout=10) as answer:
        known = operations(json.load(answer))
    launch()  # outside the try: a ZAP that somebody else started is not ours to remove
    try:
        prepare()
        seed()
        attack()
        raw = zap("alert/view/alerts")["alerts"]
        with _open(f"{ZAP}/OTHER/core/other/htmlreport/", timeout=60) as report:
            (RESULTS / "report.html").write_bytes(report.read())
    finally:
        subprocess.run(["docker", "rm", "--force", CONTAINER], capture_output=True)  # noqa: S603, S607
    (RESULTS / "alerts.json").write_text(json.dumps(raw, indent=2), encoding="utf-8")
    alerts = [
        Alert(a["pluginId"], a["name"], a["risk"], operation_of(a["method"], path, known))
        for a in raw
        for path in (urlsplit(a["url"]).path,)
    ]
    log = run("docker", "compose", "logs", "--no-log-prefix", "--since", f"{started:.0f}", "api")
    answered = answers(log, known)
    found = reasons(alerts, answered, known, MINIMUMS, ACCEPTED)
    verdict = [f"- {reason}" for reason in found] or ["No alert, and every operation was attacked."]
    summary = "\n".join(
        [
            "## OWASP ZAP on the Compose stack",
            "",
            table(answered, known, MINIMUMS),
            "",
            f"Took {time.time() - started:.0f} s.",
            "",
            *verdict,
            "",
        ]
    )
    (RESULTS / "summary.md").write_text(summary, encoding="utf-8")
    print(summary)
    return 1 if found else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ScanError, OSError) as error:
        sys.exit(f"SCAN FAILED {error}")
