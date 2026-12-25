from django.urls import path

from . import views as v

urlpatterns = [path("plans", v.Plans.as_view())]

workspace_urlpatterns = [
    path("plans/usage", v.Usage.as_view()),
    path("checkout/sandbox", v.Checkout.as_view()),
    path("checkout/sandbox/<uuid:session_id>/<str:action>", v.CheckoutAction.as_view()),
]
