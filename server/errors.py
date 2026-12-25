"""Sunucuya özgü hatalar. Metinleri doğrudan kullanıcıya gösterilir."""

from parapusula.exceptions import ParaPusulaError


class AuthError(ParaPusulaError):
    """Oturum yok ya da geçersiz (401)."""


class TooManyAttemptsError(ParaPusulaError):
    """Kısa sürede çok fazla deneme (429)."""


class ConflictError(ParaPusulaError):
    """Defter bu sırada başka bir cihazdan değiştirildi (409)."""


class SetupError(ParaPusulaError):
    """Sunucunun kurulumu eksik (503)."""
