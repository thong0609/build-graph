"""Đăng nhập theo phiên (cookie ký bằng secret) + phân quyền admin / user."""
import hmac

from fastapi import Depends, HTTPException, Request

ROLES = {"user": 1, "admin": 2}


def check_login(users, username, password):
    u = users.get(username or "")
    if not u or not u["password"]:
        return None
    if not hmac.compare_digest(u["password"].encode("utf-8"), (password or "").encode("utf-8")):
        return None
    return {"username": username, "role": u["role"], "display": u["display"]}


def current_user(request: Request):
    u = request.session.get("user")
    if not u:
        raise HTTPException(401, "Chưa đăng nhập")
    return u


def require(role):
    def dep(user=Depends(current_user)):
        if ROLES.get(user.get("role"), 0) < ROLES[role]:
            raise HTTPException(403, "Không đủ quyền (cần role %s)" % role)
        return user
    return dep


require_user = require("user")
require_admin = require("admin")
