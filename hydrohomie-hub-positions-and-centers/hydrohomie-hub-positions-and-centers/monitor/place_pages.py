from django.contrib.messages.views import SuccessMessageMixin
from django.urls import reverse_lazy
from django.views.generic import CreateView, DeleteView, ListView, UpdateView

from .forms import EvacuationCenterForm
from .models import EvacuationCenter
from .roles import OperatorRequiredMixin


class CenterListView(OperatorRequiredMixin, ListView):
    model = EvacuationCenter
    template_name = "monitor/center_list.html"
    context_object_name = "centers"


class CenterCreateView(OperatorRequiredMixin, SuccessMessageMixin, CreateView):
    form_class = EvacuationCenterForm
    template_name = "monitor/form.html"
    success_url = reverse_lazy("centers")
    success_message = "Evacuation center added."
    extra_context = {"page_title": "Add evacuation center", "back_url": reverse_lazy("centers")}


class CenterUpdateView(OperatorRequiredMixin, SuccessMessageMixin, UpdateView):
    model = EvacuationCenter
    form_class = EvacuationCenterForm
    template_name = "monitor/form.html"
    success_url = reverse_lazy("centers")
    success_message = "Evacuation center updated."
    extra_context = {"page_title": "Edit evacuation center", "back_url": reverse_lazy("centers")}


class CenterDeleteView(OperatorRequiredMixin, DeleteView):
    model = EvacuationCenter
    template_name = "monitor/confirm_delete.html"
    success_url = reverse_lazy("centers")
    extra_context = {"back_url": reverse_lazy("centers")}
