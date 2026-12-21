from fastapi import HTTPException, status


class CommerceError(HTTPException):
    """Domain error carrying a stable machine-readable error code for REST and MCP."""

    def __init__(
        self,
        code: str,
        message: str,
        status_code: int = status.HTTP_422_UNPROCESSABLE_CONTENT,
    ) -> None:
        self.code = code
        self.message = message
        super().__init__(status_code=status_code, detail={"code": code, "message": message})
