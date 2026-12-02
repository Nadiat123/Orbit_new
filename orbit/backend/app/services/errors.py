from fastapi import HTTPException


def api_error(status: int, code: str, message: str, **extra) -> HTTPException:
    """Consistent error body: {"detail": {"code": ..., "message": ..., ...}}"""
    return HTTPException(status_code=status, detail={"code": code, "message": message, **extra})
