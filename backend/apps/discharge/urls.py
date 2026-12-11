from rest_framework.routers import DefaultRouter

from apps.discharge.views import DischargeViewSet

router = DefaultRouter()
router.register("", DischargeViewSet, basename="discharge")

urlpatterns = router.urls
