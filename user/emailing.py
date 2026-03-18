from django.conf import settings
from django.contrib.auth.tokens import PasswordResetTokenGenerator
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode

from common.emailing import send_templated_email

password_reset_token_generator = PasswordResetTokenGenerator()


def send_password_reset_email(user):
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    token = password_reset_token_generator.make_token(user)
    reset_url = f"{settings.PASSWORD_RESET_FRONTEND_URL}?uid={uid}&token={token}"

    context = {
        "user": user,
        "reset_url": reset_url,
        "support_email": settings.DEFAULT_FROM_EMAIL,
    }

    return send_templated_email(
        subject="Reset your password",
        recipient_list=[user.email],
        template_name="user/emails/forgot_password.html",
        context=context,
    )
