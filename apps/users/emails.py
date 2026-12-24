import logging

from django.conf import settings
from django.contrib.auth.tokens import PasswordResetTokenGenerator , default_token_generator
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


# the username isn't included in the emails , because anyone can register with the email of someone else
# and a username like evil.com would be shown to him as a link
def send_link(user , page , token , subject , body):
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    link = f'{settings.FRONTEND_URL}/{page}?uid={uid}&token={token}'

    def send():
        try:
            send_mail(subject , body.format(link=link) , None , [user.email])
        except Exception:
            # what the user did is already saved , so he can ask for another email later
            logger.exception('could not send the %s email to user %s' , page , user.pk)

    # only after the user is actually saved
    transaction.on_commit(send)


def send_verification_email(user):
    send_link(
        user , 'verify-email' , email_verification_token.make_token(user) , 'Verify your email',
        'Hi,\n\nOpen this link to verify your email:\n{link}\n\n'
        'If you didn\'t create an account , you can ignore this email.',
    )


# the token stops working after the password changes , so it can only be used once
def send_password_reset_email(user):
    send_link(
        user , 'reset-password' , default_token_generator.make_token(user) , 'Choose a new password',
        'Hi,\n\nOpen this link to choose a new password:\n{link}\n\n'
        'If you didn\'t ask for it , you can ignore this email and your password will stay the same.',
    )
