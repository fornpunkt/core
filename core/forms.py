import logging

from django import forms
from django.contrib.auth import authenticate
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from django.contrib.auth.models import User
from django.core import signing
from django.urls import reverse_lazy
from django.utils.safestring import mark_safe
from django.utils.text import format_lazy

logger = logging.getLogger(__name__)

SIGNUP_TOKEN_SALT = 'core.forms.signup'
SIGNUP_MIN_SECONDS = 3
SIGNUP_MAX_SECONDS = 60 * 60 * 24


def make_signup_token():
    '''Returns a signed timestamp telling when the signup form was opened'''
    return signing.TimestampSigner(salt=SIGNUP_TOKEN_SALT).sign('signup')


class SignUpForm(UserCreationForm):
    '''Custom signup form ensuring lowercase usernames'''
    email = forms.EmailField()
    user_terms_url = reverse_lazy('user_terms')
    privacy_policy_url = reverse_lazy('privacy_policy')

    accepted_terms = forms.BooleanField(
        required=True,
        label='Användarvillkor',
        help_text=mark_safe(format_lazy('Jag samtycker till <a href="{terms}">användarvillkoren<a/> och <a href="{privacy}">integritetspolicyn<a/>.', terms=user_terms_url, privacy=privacy_policy_url)),
        error_messages={
            'required': 'Du måste godkänna användarvillkoren för att kunna registrera dig.',
        }
    )

    # hidden from people by the template, bots tend to fill it in
    homepage = forms.CharField(
        required=False,
        label='Lämna fältet tomt',
        widget=forms.TextInput(attrs={'autocomplete': 'off', 'tabindex': '-1'}),
    )
    form_token = forms.CharField(required=False, widget=forms.HiddenInput, initial=make_signup_token)

    class Meta:
        '''We add accepted_terms to the UserCreationForm and change the error message for username'''
        model = User
        fields = ('username', 'email', 'password1', 'password2', 'accepted_terms')

        help_texts = {
            'username': mark_safe('Obligatoriskt. 150 tecken eller färre. Endast små bokstäver, siffror och <code>-</code>.'),
        }

    def clean_username(self):
        '''make all usernames lowercase'''
        username = self.cleaned_data.get('username')
        lowercase_username = username.lower()

        forbidden = ['@', '+', '_', '.']
        if any(char in forbidden for char in lowercase_username):
             raise forms.ValidationError('Användarnamnet får inte innehålla @, +, _, eller .')

        return lowercase_username

    def clean_email(self):
        '''we check that the email is unique, however, we do not enforce this in the db so that admins can still create users needing multiple accounts'''
        email = self.cleaned_data.get('email')
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError('En användare med den här e-postadressen finns redan.')
        return email

    def clean_homepage(self):
        '''only bots are expected to fill in this field, the error is for people whose browser did it for them'''
        if self.cleaned_data.get('homepage'):
            logger.warning('Signup blocked: hidden field filled in')
            self.data = self.data.copy()
            self.data['homepage'] = ''
            self.add_error(None, 'Registreringen kunde inte skickas. Fyll i lösenordet och försök igen.')
        return ''

    def clean_form_token(self):
        '''reject forms that were never opened, are too old, or were submitted faster than a person can type'''
        token = self.cleaned_data.get('form_token')
        signer = signing.TimestampSigner(salt=SIGNUP_TOKEN_SALT)
        try:
            signer.unsign(token, max_age=SIGNUP_MAX_SECONDS)
        except signing.BadSignature:
            logger.warning('Signup blocked: missing, invalid or expired form token')
            # let the visitor submit the same page again
            self.data = self.data.copy()
            self.data['form_token'] = make_signup_token()
            self.add_error(None, 'Formuläret är för gammalt. Fyll i lösenordet och försök igen.')
            return token

        try:
            signer.unsign(token, max_age=SIGNUP_MIN_SECONDS)
        except signing.SignatureExpired:
            return token

        logger.warning('Signup blocked: form submitted too fast')
        self.add_error(None, 'Formuläret skickades för snabbt. Vänta några sekunder och försök igen.')
        return token


class LoginForm(AuthenticationForm):
    '''Custom login form ensuring lowercase usernames'''
    def clean(self):
        username = self.cleaned_data.get('username').lower()
        password = self.cleaned_data.get('password')

        if username is not None and password:
            self.user_cache = authenticate(
                self.request, username=username, password=password
            )
            if self.user_cache is None:
                raise self.get_invalid_login_error()
            else:
                self.confirm_login_allowed(self.user_cache)

        return self.cleaned_data
