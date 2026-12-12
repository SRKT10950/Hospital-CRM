from django.urls import path

from apps.core.consumers import DataChangesConsumer

websocket_urlpatterns = [path("ws/events/", DataChangesConsumer.as_asgi())]
