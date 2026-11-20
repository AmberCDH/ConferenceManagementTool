from flask import Blueprint, g

from app.auth.auth import login_required

bp = Blueprint("me", __name__, url_prefix="/api")


@bp.get("/me")
@login_required
def me():
    return {
        "sub": g.claims["sub"],
        "username": g.claims.get("preferred_username"),
        "email": g.claims.get("email"),
    }