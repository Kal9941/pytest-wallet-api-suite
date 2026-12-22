"""Home page."""

from fastapi import APIRouter, Depends, Request, Response

from wallet.web.routing import HtmlRoute
from wallet.web.security import WebUserDep, check_origin
from wallet.web.templating import render

router = APIRouter(
    route_class=HtmlRoute, include_in_schema=False, dependencies=[Depends(check_origin)]
)


@router.get("/")
async def home(request: Request, user_id: WebUserDep) -> Response:
    return render(request, "home.html")
