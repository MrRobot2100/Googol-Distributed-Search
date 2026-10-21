"""Ajudas para gRPC partilhadas pelos servidores."""
import grpc


def todo(context, what):
    """Responde UNIMPLEMENTED a um método que ainda não foi feito."""
    context.abort(grpc.StatusCode.UNIMPLEMENTED, f"TODO: {what}")
