// Each attack gets its own Idempotency-Key: with the recorded one, the API would answer
// "key reused" before it reads the attack. Requests that came through the proxy keep theirs.
var PROXY = 1;

function sendingRequest(message, initiator, helper) {
  var header = message.getRequestHeader();
  if (initiator !== PROXY && header.getHeader("Idempotency-Key") !== null) {
    header.setHeader("Idempotency-Key", "zap-" + java.util.UUID.randomUUID());
  }
}

function responseReceived(message, initiator, helper) {}
