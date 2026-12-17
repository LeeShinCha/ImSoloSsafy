"""앱 밖 웹 계정 삭제 요청 페이지 (Google Play 정책, T-07). URL: /account/delete/"""

from django import forms
from django.http import HttpRequest, HttpResponse
from django.shortcuts import render
from django.views.decorators.http import require_http_methods

from accounts.services import AuthService, OtpInvalid, verify_for_deletion, withdraw


class EmailForm(forms.Form):
    email = forms.EmailField(label="SSAFY 이메일", max_length=255)


class CodeForm(forms.Form):
    email = forms.EmailField(widget=forms.HiddenInput)
    code = forms.RegexField(label="인증 코드 6자리", regex=r"^\d{6}$")
    confirm = forms.BooleanField(label="계정과 모든 데이터를 삭제하는 데 동의합니다", required=True)


@require_http_methods(["GET", "POST"])
def delete_account(request: HttpRequest) -> HttpResponse:
    step = request.POST.get("step", "email")
    if request.method == "POST" and step == "email":
        form = EmailForm(request.POST)
        if form.is_valid():
            AuthService.request_otp(form.cleaned_data["email"])  # 명단 포함 여부와 무관하게 같은 화면
            code_form = CodeForm(initial={"email": form.cleaned_data["email"]})
            return render(request, "accounts/delete_code.html", {"form": code_form})
        return render(request, "accounts/delete_email.html", {"form": form})
    if request.method == "POST" and step == "code":
        code_form = CodeForm(request.POST)
        if code_form.is_valid():
            try:
                user_id = verify_for_deletion(code_form.cleaned_data["email"], code_form.cleaned_data["code"])
            except OtpInvalid:
                code_form.add_error("code", "인증 코드가 맞지 않거나 만료되었습니다")
            else:
                withdraw(user_id)
                return render(request, "accounts/delete_done.html")
        return render(request, "accounts/delete_code.html", {"form": code_form})
    return render(request, "accounts/delete_email.html", {"form": EmailForm()})
