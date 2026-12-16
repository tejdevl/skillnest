from django import forms
from django.contrib import admin
from django.db import transaction

from moderation.services import audit, authorized, verify_company

from .images import clean_company_image
from .models import Company, parse_founded_year, website_url_validator


class FoundedYearFormField(forms.Field):
    def to_python(self, value):
        if value in self.empty_values:
            return None
        return parse_founded_year(value)


class CompanyAdminForm(forms.ModelForm):
    founded_year = FoundedYearFormField(required=False, widget=forms.TextInput(attrs={"inputmode": "numeric"}))
    website = forms.CharField(required=False, max_length=200, validators=[website_url_validator], widget=forms.URLInput)
    logo = forms.FileField(required=False, widget=forms.ClearableFileInput)
    cover_image = forms.FileField(required=False, widget=forms.ClearableFileInput)

    class Meta:
        model = Company
        fields = "__all__"

    def clean_logo(self):
        upload = self.cleaned_data["logo"]
        return clean_company_image(upload) if "logo" in self.changed_data and upload else upload

    def clean_cover_image(self):
        upload = self.cleaned_data["cover_image"]
        return clean_company_image(upload) if "cover_image" in self.changed_data and upload else upload


@admin.register(Company)
class CompanyAdmin(admin.ModelAdmin):
    form = CompanyAdminForm
    list_display = ("name", "industry", "location", "is_verified", "is_active", "is_moderated", "owner")
    list_filter = ("is_verified", "is_active", "is_moderated", "industry")
    search_fields = ("name", "location", "owner__email")
    autocomplete_fields = ("owner",)

    def get_readonly_fields(self, request, obj=None):
        readonly = ["slug", "created_at", "updated_at", "is_moderated"]
        if obj:
            readonly.append("owner")
        if not authorized(request.user, "companies.change_company", "companies.verify_company"):
            readonly.append("is_verified")
        if not authorized(request.user, "companies.change_company", "moderation.moderate_content"):
            readonly.append("is_active")
        return readonly

    def has_delete_permission(self, request, obj=None):
        return False

    @transaction.atomic
    def save_model(self, request, obj, form, change):
        if change:
            current = Company.objects.select_for_update(no_key=True).get(pk=obj.pk)
            fields = set(form.changed_data)
            if "is_verified" in fields:
                verify_company(request.user, obj.pk, obj.is_verified, "Company verification changed in Django admin.")
                fields.remove("is_verified")
            if "is_active" in fields and current.is_active != obj.is_active:
                audit(request.user, "company_availability", "company", obj.pk, "Company availability changed in Django admin.",
                      {"active": current.is_active}, {"active": obj.is_active})
            if fields:
                obj.save(update_fields=[*fields, "updated_at"])
        else:
            super().save_model(request, obj, form, change)
            if obj.is_verified:
                audit(request.user, "company_verification", "company", obj.pk, "Verified company created in Django admin.",
                      {}, {"verified": True})
