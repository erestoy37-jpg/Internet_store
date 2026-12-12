from rest_framework.authentication import SessionAuthentication


class CsrfSessionAuthentication(SessionAuthentication):
    """Сесійна автентифікація, що вимагає CSRF-токен для небезпечних запитів
    (POST, PATCH, DELETE) навіть для гостей.

    Кошик і замовлення гостя живуть у сесії (cookie). Без цієї перевірки чужий сайт
    міг би від імені відвідувача додавати товари в кошик або створювати замовлення.
    Токен береться з GET /api/v1/csrf/ і передається в заголовку X-CSRFToken.
    """

    def authenticate(self, request):
        result = super().authenticate(request)
        if result is None:               # гість: стандартний клас CSRF не перевіряє
            self.enforce_csrf(request)
        return result