from .base import EnhanceProvider, ProviderUnavailable, Tags
from .cli_tool import CliToolProvider
from .imagegen_api import ImageGenApiProvider

PROVIDERS = {"api": ImageGenApiProvider, "cli": CliToolProvider}


def get_provider(name: str) -> EnhanceProvider:
    try:
        return PROVIDERS[name]()
    except KeyError:
        raise ValueError(f"unknown provider {name!r}; choose from {sorted(PROVIDERS)}") from None


__all__ = ["EnhanceProvider", "ProviderUnavailable", "Tags", "get_provider", "PROVIDERS"]
