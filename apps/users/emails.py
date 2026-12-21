import logging

from django.conf import settings
from django.contrib.auth.tokens import PasswordResetTokenGenerator
from django.core.mail import send_mail
from django.db import transaction
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode

logger = logging.getLogger(__name__)


# the token only works for the current email , and only until the email gets verified
# it expires after PASSWORD_RESET_TIMEOUT (3 days by default)
class EmailVerificationTokenGenerator(PasswordResetTokenGenerator):
    # different from the password reset tokens , so one can't be used as the other
    key_salt = 'apps.users.emails.EmailVerificationTokenGenerator'

    def _make_hash_value(self , user , timestamp):
        return f'{user.pk}{user.email}{user.email_verified}{timestamp}'


email_verification_token = EmailVerificationTokenGenerator()


def send_verification_email(user):
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    token = email_verification_token.make_token(user)
    link = f'{settings.FRONTEND_URL}/verify-email?uid={uid}&token={token}'

    # emails printed in the terminal encode long lines , so the link can't be copied from there
    if settings.DEBUG:
        logger.info('verification link for user %s: %s' , user.pk , link)

    # the username isn't included , because anyone can register with the email of someone else
    # and a username like evil.com would be shown to him as a link
    def send():
        try:
            send_mail(
                'Verify your email',
                f'Hi,\n\nOpen this link to verify your email:\n{link}\n\n'
                'If you didn\'t create an account , you can ignore this email.',
                None,
                [user.email],
            )
        except Exception:
            # the account is already saved , so the user can ask for another email later
            logger.exception('could not send the verification email to user %s' , user.pk)

    # only after the user is actually saved
    transaction.on_commit(send)
