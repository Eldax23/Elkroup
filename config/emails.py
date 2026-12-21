from django.core.mail.backends.console import EmailBackend


# prints the emails as simple text while developing
# the default one from django encodes long lines , which breaks the links when they are copied
class ReadableEmailBackend(EmailBackend):
    def write_message(self , message):
        self.stream.write(f"{'-' * 30} email {'-' * 30}\n")
        self.stream.write(f"to: {' , '.join(message.to)}\nsubject: {message.subject}\n\n{message.body}\n")
        self.stream.write('-' * 67 + '\n')
