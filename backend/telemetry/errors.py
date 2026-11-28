import logging

from django.http import JsonResponse
from rest_framework.exceptions import APIException, ParseError, ValidationError
from rest_framework.response import Response
from rest_framework.views import exception_handler, set_rollback

logger = logging.getLogger(__name__)


class DatabaseUnavailable(APIException):
    status_code = 503
    default_detail = "Base de datos no disponible"


def api_exception_handler(exc, context):
    """Translate DRF failures to the public Spanish JSON contract."""
    response = exception_handler(exc, context)
    if response is None:
        logger.exception("Unexpected API error", exc_info=exc)
        set_rollback()
        return Response({"error": "Error interno del servidor"}, status=500)

    if isinstance(exc, (ParseError, ValidationError)):
        if isinstance(exc, ParseError):
            fields = {"body": "El cuerpo debe contener JSON válido"}
        elif isinstance(exc.detail, dict):
            fields = {
                ("body" if key == "non_field_errors" else key): str(
                    value[0] if isinstance(value, list) else value
                )
                for key, value in exc.detail.items()
            }
        else:
            fields = {"body": str(exc.detail[0])}
        response.data = {
            "error": "Datos inválidos",
            "message": next(iter(fields.values())),
            "fields": fields,
        }
    else:
        messages = {
            404: "Vehículo no encontrado",
            405: "Método no permitido",
            406: "Formato de respuesta no aceptado",
            415: "Tipo de contenido no admitido",
            503: DatabaseUnavailable.default_detail,
        }
        response.data = {
            "error": messages.get(response.status_code, "Error en la solicitud")
        }
    return response


def route_not_found(request, exception):
    return JsonResponse({"error": "Ruta no encontrada"}, status=404)
