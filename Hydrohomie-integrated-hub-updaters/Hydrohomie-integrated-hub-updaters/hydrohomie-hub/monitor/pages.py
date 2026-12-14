from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.messages.views import SuccessMessageMixin
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.http import HttpResponse
from django.urls import reverse_lazy
from django.contrib.auth import get_user_model, login
from datetime import timedelta
from .forms import AdminSetupForm, AnnouncementForm, AppAccountProvisionForm, NodeForm, ResidentForm, ThresholdForm
from django.conf import settings
from django.contrib import messages
from django.contrib.messages.views import SuccessMessageMixin
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views import View
from django.contrib.auth.mixins import UserPassesTestMixin
from axes.models import AccessAttempt
from .models import Alert
from .publisher import OFFLINE_AFTER
from . import envsettings
from .control_forms import ControlSettingsForm
from django.shortcuts import get_object_or_404, redirect
from .roles import ADMIN, AdminRequiredMixin, OperatorRequiredMixin, ViewerRequiredMixin, role_of, set_role
from .forms import UserCreateForm, UserEditForm
from .models import AuditLog
from .forms import NodePublicForm
from .models import Announcement, PublishStatus, SensorNode
from .roles import AdminRequiredMixin, OperatorRequiredMixin, ViewerRequiredMixin

from .publisher import config_problem, publish_once
from django.views.generic import (
    CreateView,
    DeleteView,
    FormView,
    ListView,
    TemplateView,
    UpdateView,
)

from .forms import AnnouncementForm, ResidentForm, ThresholdForm
from .models import AlertThreshold, Announcement, Resident, SMSLog


def robots_txt(request):
    return HttpResponse("User-agent: *\nDisallow: /\n", content_type="text/plain")


class MonitoringView(ViewerRequiredMixin, TemplateView):
    template_name = "monitor/monitoring.html"

class AuditLogView(AdminRequiredMixin, ListView):
    model = AuditLog
    template_name = "monitor/audit_list.html"
    context_object_name = "entries"
    paginate_by = 50
# ---------- Thresholds ----------
class ThresholdListView(OperatorRequiredMixin, ListView):
    model = AlertThreshold
    template_name = "monitor/threshold_list.html"
    context_object_name = "thresholds"

    def get_queryset(self):
        return AlertThreshold.objects.select_related("node").order_by("node__node_id")


class ThresholdCreateView(OperatorRequiredMixin, SuccessMessageMixin, CreateView):
    form_class = ThresholdForm
    template_name = "monitor/form.html"
    success_url = reverse_lazy("thresholds")
    success_message = "Threshold saved."
    extra_context = {"page_title": "Add threshold", "back_url": reverse_lazy("thresholds")}


class ThresholdUpdateView(OperatorRequiredMixin, SuccessMessageMixin, UpdateView):
    model = AlertThreshold
    form_class = ThresholdForm
    template_name = "monitor/form.html"
    success_url = reverse_lazy("thresholds")
    success_message = "Threshold updated."
    extra_context = {"page_title": "Edit threshold", "back_url": reverse_lazy("thresholds")}


def send_announcement_sms_once(request, announcement):
    """Text residents when the box was ticked, and never twice for the same announcement."""
    from .sms import dispatch_announcement_sms
    claimed = Announcement.objects.filter(pk=announcement.pk, send_sms=True, sms_sent_at__isnull=True) \
        .update(sms_sent_at=timezone.now())
    if claimed:
        count = dispatch_announcement_sms(announcement)
        messages.info(request, f"SMS queued for {count} resident(s). Check the SMS Log for delivery.")


# ---------- Announcements ----------
class AnnouncementListView(OperatorRequiredMixin, ListView):
    model = Announcement
    template_name = "monitor/announcement_list.html"
    context_object_name = "announcements"
    paginate_by = 20

    def get_queryset(self):
        return Announcement.objects.select_related("created_by")


class AnnouncementCreateView(OperatorRequiredMixin, SuccessMessageMixin, CreateView):
    form_class = AnnouncementForm
    template_name = "monitor/form.html"
    success_url = reverse_lazy("announcements")
    success_message = "Announcement saved."
    extra_context = {
        "page_title": "New announcement",
        "back_url": reverse_lazy("announcements"),
    }

    def form_valid(self, form):
        form.instance.created_by = self.request.user
        response = super().form_valid(form)
        send_announcement_sms_once(self.request, self.object)
        return response


class AnnouncementUpdateView(OperatorRequiredMixin, SuccessMessageMixin, UpdateView):
    model = Announcement
    form_class = AnnouncementForm
    template_name = "monitor/form.html"
    success_url = reverse_lazy("announcements")
    success_message = "Announcement updated."
    extra_context = {
        "page_title": "Edit announcement",
        "back_url": reverse_lazy("announcements"),
    }

    def form_valid(self, form):
        response = super().form_valid(form)
        send_announcement_sms_once(self.request, self.object)
        return response


class AnnouncementDeleteView(OperatorRequiredMixin, DeleteView):
    model = Announcement
    template_name = "monitor/confirm_delete.html"
    success_url = reverse_lazy("announcements")
    extra_context = {"back_url": reverse_lazy("announcements")}


# ---------- Residents ----------
class ResidentListView(OperatorRequiredMixin, ListView):
    model = Resident
    template_name = "monitor/resident_list.html"
    context_object_name = "residents"
    paginate_by = 25

    def get_queryset(self):
        # Names, phones and addresses are encrypted, so search and sort here instead of in the database.
        rows = list(Resident.objects.select_related("node", "app_account"))
        self.q = self.request.GET.get("q", "").strip()
        if self.q:
            needle = self.q.lower()
            digits = needle.replace(" ", "").replace("-", "")
            phones = {digits, "+63" + digits[1:]} if digits.startswith("0") else {digits}
            rows = [r for r in rows if needle in r.full_name.lower() or needle in r.address.lower()
                    or any(p in r.phone_number for p in phones)]
        rows.sort(key=lambda r: r.full_name.lower())
        return rows

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["q"] = self.q
        return context


class ResidentCreateView(OperatorRequiredMixin, SuccessMessageMixin, CreateView):
    form_class = ResidentForm
    template_name = "monitor/form.html"
    success_url = reverse_lazy("residents")
    success_message = "Resident added."
    extra_context = {"page_title": "Add resident", "back_url": reverse_lazy("residents")}


class ResidentUpdateView(OperatorRequiredMixin, SuccessMessageMixin, UpdateView):
    model = Resident
    form_class = ResidentForm
    template_name = "monitor/form.html"
    success_url = reverse_lazy("residents")
    success_message = "Resident updated."
    extra_context = {"page_title": "Edit resident", "back_url": reverse_lazy("residents")}


class ResidentDeleteView(OperatorRequiredMixin, DeleteView):
    model = Resident
    template_name = "monitor/confirm_delete.html"
    success_url = reverse_lazy("residents")
    extra_context = {"back_url": reverse_lazy("residents")}


# ---------- SMS log ----------
class SMSLogListView(OperatorRequiredMixin, ListView):
    model = SMSLog
    template_name = "monitor/smslog_list.html"
    context_object_name = "logs"
    paginate_by = 50

    def get_queryset(self):
        return SMSLog.objects.select_related("resident")

class PublicSiteView(OperatorRequiredMixin, TemplateView):
    template_name = "monitor/public_site.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        status = PublishStatus.load()
        now = timezone.now()
        interval = max(10, settings.PUBLIC_PUBLISH_INTERVAL)
        window = max(interval, 60) * 3 + 10
        running = (status.last_attempt_at is not None
                   and now - status.last_attempt_at <= timedelta(seconds=window))
        if status.last_success_at is None:
            health = "never"
        elif now - status.last_success_at <= timedelta(seconds=120):
            health = "ok"
        else:
            health = "stale"
        context.update({
            "problem": config_problem(),
            "site_url": settings.PUBLIC_SITE_URL,
            "token_set": bool(settings.PUBLIC_SITE_TOKEN),
            "status": status,
            "publisher_running": running,
            "health": health,
            "nodes": SensorNode.objects.filter(is_active=True).order_by("node_id"),
            "public_notes": Announcement.objects.filter(publish_to_public=True, is_active=True).count(),
        })
        return context


class PublicSiteSendView(OperatorRequiredMixin, View):
    http_method_names = ["post"]

    def post(self, request):
        if publish_once():
            messages.success(request, "Sent to the public site.")
        else:
            messages.error(request, f"Could not send: {PublishStatus.load().last_error}")
        return redirect("public-site")


class NodePublicUpdateView(OperatorRequiredMixin, SuccessMessageMixin, UpdateView):
    model = SensorNode
    form_class = NodePublicForm
    template_name = "monitor/form.html"
    success_url = reverse_lazy("public-site")
    success_message = "Zone settings saved."
    extra_context = {"page_title": "Public settings for a zone", "back_url": reverse_lazy("public-site")}

# ---------- Nodes ----------
class NodeListView(OperatorRequiredMixin, ListView):
    model = SensorNode
    template_name = "monitor/node_list.html"
    context_object_name = "nodes"

    def get_queryset(self):
        return SensorNode.objects.select_related("threshold").order_by("node_id")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        now = timezone.now()
        nodes = list(context["nodes"])
        for node in nodes:
            if node.last_seen is None:
                node.health = "never"
            elif now - node.last_seen <= OFFLINE_AFTER:
                node.health = "online"
            else:
                node.health = "offline"
        context["nodes"] = nodes
        return context


class NodeCreateView(AdminRequiredMixin, SuccessMessageMixin, CreateView):
    form_class = NodeForm
    template_name = "monitor/form.html"
    success_url = reverse_lazy("nodes")
    success_message = "Node added."
    extra_context = {"page_title": "Add node", "back_url": reverse_lazy("nodes")}


class NodeUpdateView(AdminRequiredMixin, SuccessMessageMixin, UpdateView):
    model = SensorNode
    form_class = NodeForm
    template_name = "monitor/form.html"
    success_url = reverse_lazy("nodes")
    success_message = "Node updated."
    extra_context = {"page_title": "Edit node", "back_url": reverse_lazy("nodes")}


# ---------- First-run setup ----------
class SetupView(FormView):
    template_name = "monitor/setup.html"
    form_class = AdminSetupForm

    def dispatch(self, request, *args, **kwargs):
        if get_user_model().objects.exists():
            return redirect("login")
        return super().dispatch(request, *args, **kwargs)

    def form_valid(self, form):
        user = form.save(commit=False)
        user.is_staff = user.is_superuser = True
        user.save()
        login(self.request, user, backend="django.contrib.auth.backends.ModelBackend")
        messages.success(self.request, "Administrator account created.")
        return redirect("dashboard")
    
class SystemStatusView(UserPassesTestMixin, TemplateView):
    template_name = "monitor/system_status.html"

    def test_func(self):
        return self.request.user.is_staff

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        now = timezone.now()
        nodes = list(SensorNode.objects.filter(is_active=True))
        online = sum(1 for n in nodes if n.last_seen and now - n.last_seen <= OFFLINE_AFTER)
        status = PublishStatus.load()
        context.update({
            "db_engine": settings.DATABASES["default"]["ENGINE"].rsplit(".", 1)[-1],
            "data_dir": settings.DATA_DIR,
            "https_profile": settings.HTTPS_ONLY,
            "nodes_total": len(nodes),
            "nodes_online": online,
            "active_alerts": Alert.objects.filter(status=Alert.Status.ACTIVE).count(),
            "sms_enabled": settings.SMS_ENABLED,
            "sms_provider": settings.SMS_PROVIDER.title(),
            "sms_configured": (bool(settings.SEMAPHORE_API_KEY) if settings.SMS_PROVIDER == "semaphore"
                               else bool(settings.TWILIO_ACCOUNT_SID and settings.TWILIO_AUTH_TOKEN)),
            "publish_problem": config_problem(),
            "publish_status": status,
            "failed_logins": AccessAttempt.objects.count(),
        })
        return context
    
class ControlSettingsView(UserPassesTestMixin, FormView):
    template_name = "monitor/control_settings.html"
    form_class = ControlSettingsForm
    success_url = reverse_lazy("control-settings")

    def test_func(self):
        return self.request.user.is_staff

    def get_initial(self):
        return envsettings.initial()

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["secret_status"] = envsettings.secrets_set()
        return kwargs

    def form_valid(self, form):
        changed = envsettings.save(form.cleaned_data, self.request.user)
        if changed:
            messages.success(self.request, "Saved. Use Restart services on the droplet icon to apply.")
        else:
            messages.info(self.request, "Nothing changed.")
        return super().form_valid(form)
    
# ---------- Users ----------
class UserListView(AdminRequiredMixin, ListView):
    template_name = "monitor/user_list.html"
    context_object_name = "users"

    def get_queryset(self):
        return get_user_model().objects.order_by("username")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        users = list(context["users"])
        for user in users:
            user.role = role_of(user)
        context["users"] = users
        return context


class UserCreateView(AdminRequiredMixin, SuccessMessageMixin, CreateView):
    form_class = UserCreateForm
    template_name = "monitor/form.html"
    success_url = reverse_lazy("users")
    success_message = "User created."
    extra_context = {"page_title": "Add user", "back_url": reverse_lazy("users")}


class UserEditView(AdminRequiredMixin, FormView):
    template_name = "monitor/form.html"
    form_class = UserEditForm
    success_url = reverse_lazy("users")

    def get_target(self):
        return get_object_or_404(get_user_model(), pk=self.kwargs["pk"], is_superuser=False)

    def get_initial(self):
        target = self.get_target()
        return {"role": role_of(target), "is_active": target.is_active}

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["page_title"] = f"Edit {self.get_target().username}"
        context["back_url"] = reverse_lazy("users")
        return context

    def form_valid(self, form):
        target = self.get_target()
        role = form.cleaned_data["role"]
        active = form.cleaned_data["is_active"]
        if target.pk == self.request.user.pk and (role != ADMIN or not active):
            messages.error(self.request, "You cannot lower your own role or deactivate yourself.")
            return redirect("user-edit", pk=target.pk)
        set_role(target, role)
        target.is_active = active
        target.save(update_fields=["is_active"])
        messages.success(self.request, f"Saved {target.username}.")
        return super().form_valid(form)


# ---------- Resident app: help requests (SOS) ----------
from django.http import JsonResponse  # noqa: E402

from . import sos as sos_rules  # noqa: E402
from .audit import record as audit_record  # noqa: E402
from .forms import EvacuationCenterForm  # noqa: E402
from .models import EvacuationCenter, SosRequest  # noqa: E402


class SosListView(OperatorRequiredMixin, TemplateView):
    template_name = "monitor/sos_list.html"


class SosDataView(OperatorRequiredMixin, View):
    """Polled every few seconds by the SOS page."""

    def get(self, request):
        since = timezone.now() - timedelta(hours=12)
        rows = SosRequest.objects.filter(
            Q(status__in=SosRequest.ACTIVE) | Q(updated_at__gte=since))[:100]
        response = JsonResponse({"server_time": sos_rules.iso(timezone.now()),
                                 "requests": [sos_rules.serialize(r) for r in rows]})
        response["Cache-Control"] = "no-store"
        return response


class SosStatusView(OperatorRequiredMixin, View):
    def post(self, request, pk):
        status = request.POST.get("status", "")
        if status not in sos_rules.DISPATCHER_STATUSES:
            return JsonResponse({"error": "unknown status"}, status=400)
        sos = get_object_or_404(SosRequest, pk=pk)
        if not sos_rules.set_status(sos, status, request.user.get_username()):
            return JsonResponse({"error": "This request is already finished or unchanged."}, status=409)
        audit_record(request.user, "sos-status", f"sos={sos.pk} -> {status}")
        return JsonResponse({"ok": True, "status": sos.status})


# ---------- Resident app: evacuation centers ----------
class CenterListView(OperatorRequiredMixin, ListView):
    model = EvacuationCenter
    template_name = "monitor/center_list.html"
    context_object_name = "centers"


class CenterCreateView(OperatorRequiredMixin, SuccessMessageMixin, CreateView):
    form_class = EvacuationCenterForm
    template_name = "monitor/form.html"
    success_url = reverse_lazy("centers")
    success_message = "Evacuation center saved."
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


# ---------- Resident app: accounts ----------
from django.contrib.auth.hashers import make_password  # noqa: E402
from django.db.models import Count, Max  # noqa: E402

from .forms import AppPasswordForm, ResidentReplyForm  # noqa: E402
from .models import AppAccount, ResidentConversation, ResidentMessage  # noqa: E402


class AppAccountListView(OperatorRequiredMixin, ListView):
    """Every resident who signed up in the phone app. Their role is always Resident."""
    model = AppAccount
    template_name = "monitor/appaccount_list.html"
    context_object_name = "accounts"
    paginate_by = 25

    def get_queryset(self):
        rows = list(AppAccount.objects.select_related("resident")
                    .annotate(last_active=Max("tokens__last_used"), sos_count=Count("sos_requests", distinct=True))
                    .order_by("-created_at"))
        self.q = self.request.GET.get("q", "").strip()
        if self.q:
            needle = self.q.lower()
            digits = needle.replace(" ", "").replace("-", "")
            phones = {digits, "+63" + digits[1:]} if digits.startswith("0") else {digits}
            rows = [a for a in rows if needle in a.username or needle in a.resident.full_name.lower()
                    or any(p in a.resident.phone_number for p in phones)]
        return rows

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["q"] = self.q
        context["total"] = AppAccount.objects.count()
        context["blocked"] = AppAccount.objects.filter(is_active=False).count()
        context["unverified"] = AppAccount.objects.filter(is_verified=False).count()
        return context


class ResidentMessagesView(OperatorRequiredMixin, View):
    template_name = "monitor/resident_messages.html"

    def conversations(self):
        rows = list(
            ResidentConversation.objects.select_related("account__resident")
            .prefetch_related("messages")
            .order_by("-updated_at")
        )
        for conversation in rows:
            conversation.latest_message = conversation.messages.order_by("-created_at", "-pk").first()
            conversation.unread_count = conversation.messages.filter(
                sender=ResidentMessage.Sender.RESIDENT, read_by_staff=False,
            ).count()
        return rows

    def get(self, request):
        conversations = self.conversations()
        requested = request.GET.get("conversation", "")
        selected = next((item for item in conversations if str(item.pk) == requested), None)
        if selected is None and conversations:
            selected = conversations[0]
        thread = []
        if selected is not None:
            ResidentMessage.objects.filter(
                conversation=selected, sender=ResidentMessage.Sender.RESIDENT,
                read_by_staff=False,
            ).update(read_by_staff=True)
            selected.unread_count = 0
            thread = list(selected.messages.order_by("created_at", "pk"))
        return render(request, self.template_name, {
            "conversations": conversations,
            "selected": selected,
            "thread": thread,
            "form": ResidentReplyForm(),
        })

    def post(self, request):
        conversation = get_object_or_404(
            ResidentConversation.objects.select_related("account"),
            pk=request.POST.get("conversation"),
        )
        form = ResidentReplyForm(request.POST)
        if not form.is_valid():
            return render(request, self.template_name, {
                "conversations": self.conversations(),
                "selected": conversation,
                "thread": list(conversation.messages.order_by("created_at", "pk")),
                "form": form,
            })
        now = timezone.now()
        ResidentMessage.objects.create(
            conversation=conversation,
            sender=ResidentMessage.Sender.STAFF,
            staff_user=request.user,
            body=form.cleaned_data["body"].strip(),
            read_by_staff=True,
            read_by_resident=False,
            created_at=now,
        )
        conversation.updated_at = now
        conversation.save(update_fields=["updated_at"])
        audit_record(request.user, "resident-message-reply", f"account={conversation.account_id}")
        messages.success(request, "Reply sent to the resident.")
        return redirect(f"{reverse_lazy('resident-messages')}?conversation={conversation.pk}")


class AppAccountProvisionView(OperatorRequiredMixin, FormView):
    form_class = AppAccountProvisionForm
    template_name = "monitor/form.html"
    success_url = reverse_lazy("app-accounts")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update(
            page_title="Create a resident app account",
            back_url=reverse_lazy("app-accounts"),
        )
        return context

    def form_valid(self, form):
        try:
            with transaction.atomic():
                account = form.save()
        except IntegrityError:
            form.add_error(None, "This resident or username already has an app account.")
            return self.form_invalid(form)
        audit_record(self.request.user, "app-account-create", f"account={account.pk}")
        messages.success(
            self.request,
            f"Created {account.username}. Give the resident their username and password securely.",
        )
        return super().form_valid(form)


class AppAccountToggleView(OperatorRequiredMixin, View):
    """Block or unblock a resident. A blocked resident is signed out and cannot sign in."""

    def post(self, request, pk):
        account = get_object_or_404(AppAccount, pk=pk)
        account.is_active = not account.is_active
        account.save(update_fields=["is_active"])
        if not account.is_active:
            account.tokens.all().delete()
        audit_record(request.user, "app-account-" + ("unblock" if account.is_active else "block"),
                     f"account={account.pk}")
        messages.success(request, f"{account.username} is now {'active' if account.is_active else 'blocked'}.")
        return redirect("app-accounts")


class AppAccountVerifyView(OperatorRequiredMixin, View):
    def post(self, request, pk):
        account = get_object_or_404(AppAccount, pk=pk)
        account.is_verified = not account.is_verified
        account.save(update_fields=["is_verified"])
        audit_record(
            request.user,
            "app-account-" + ("verify" if account.is_verified else "unverify"),
            f"account={account.pk}",
        )
        status = "verified" if account.is_verified else "requires verification"
        messages.success(request, f"{account.username} {status}.")
        return redirect("app-accounts")


class AppAccountSignOutView(OperatorRequiredMixin, View):
    def post(self, request, pk):
        account = get_object_or_404(AppAccount, pk=pk)
        count = account.tokens.count()
        account.tokens.all().delete()
        audit_record(request.user, "app-account-signout", f"account={account.pk}")
        messages.success(request, f"{account.username} was signed out of {count} phone(s).")
        return redirect("app-accounts")


class AppAccountPasswordView(AdminRequiredMixin, FormView):
    """For a resident who forgot the password. Admin only: it lets someone sign in as that resident."""
    form_class = AppPasswordForm
    template_name = "monitor/form.html"
    success_url = reverse_lazy("app-accounts")

    def dispatch(self, request, *args, **kwargs):
        self.account = get_object_or_404(AppAccount, pk=kwargs["pk"])
        return super().dispatch(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update(page_title=f"New password for {self.account.username}", back_url=reverse_lazy("app-accounts"))
        return context

    def form_valid(self, form):
        self.account.password_hash = make_password(form.cleaned_data["password"])
        self.account.save(update_fields=["password_hash"])
        self.account.tokens.all().delete()
        audit_record(self.request.user, "app-account-password", f"account={self.account.pk}")
        messages.success(self.request, f"Password changed for {self.account.username}. Tell the resident in person or by phone.")
        return super().form_valid(form)


class AppAccountEraseView(AdminRequiredMixin, DeleteView):
    """Privacy request: delete the resident, their app account, and personal data in their help-request and SMS records."""
    model = AppAccount
    template_name = "monitor/confirm_delete.html"
    success_url = reverse_lazy("app-accounts")
    extra_context = {"back_url": reverse_lazy("app-accounts"),
                     "warning": "This permanently erases the resident (name, phone, address), the app account and the "
                                "personal details in their help requests and SMS records. It cannot be undone."}

    def form_valid(self, form):
        account = self.get_object()
        audit_record(self.request.user, "app-account-erase", f"account={account.pk}")
        resident = account.resident
        response = super().form_valid(form)
        resident.delete()
        messages.success(self.request, "Resident erased.")
        return response
