"""AI provider configuration for different cases."""

from dataclasses import dataclass
from typing import Dict, List, Optional

from app.providers.base import ProviderType


@dataclass(frozen=True)
class ProviderSettings:
    """Configuration for a single provider call."""

    provider: ProviderType
    model: str


@dataclass(frozen=True)
class ProviderConfig:
    """Provider configuration with fallback support."""

    primary: ProviderSettings
    fallback: Optional[ProviderSettings] = None

    def chain(self) -> List[ProviderSettings]:
        """Return sequence of provider call attempts."""
        attempts: List[ProviderSettings] = [self.primary]
        if self.fallback:
            attempts.append(self.fallback)
        return attempts


@dataclass(frozen=True)
class CaseProviderConfig:
    """Provider configuration for a case."""

    dialogue: ProviderConfig
    reviewer: ProviderConfig


_CASE_PROVIDER_CONFIG: Dict[str, CaseProviderConfig] = {
    "career_dialog": CaseProviderConfig(
        dialogue=ProviderConfig(
            primary=ProviderSettings(provider=ProviderType.OPENAI, model="gpt-5-mini"),
        ),
        reviewer=ProviderConfig(
            primary=ProviderSettings(provider=ProviderType.GEMINI, model="gemini-2.5-flash"),
            fallback=ProviderSettings(provider=ProviderType.OPENAI, model="gpt-5"),
        ),
    ),
    "fb_employee": CaseProviderConfig(
         dialogue=ProviderConfig(
            primary=ProviderSettings(provider=ProviderType.OPENAI, model="gpt-5-mini"),
        ),
        reviewer=ProviderConfig(
            primary=ProviderSettings(provider=ProviderType.GEMINI, model="gemini-2.5-flash"),
            fallback=ProviderSettings(provider=ProviderType.OPENAI, model="gpt-5"),
        ),
    ),
    "fb_peer": CaseProviderConfig(
         dialogue=ProviderConfig(
            primary=ProviderSettings(provider=ProviderType.OPENAI, model="gpt-5-mini"),
        ),
        reviewer=ProviderConfig(
            primary=ProviderSettings(provider=ProviderType.GEMINI, model="gemini-2.5-flash"),
            fallback=ProviderSettings(provider=ProviderType.OPENAI, model="gpt-5"),
        ),
    ),
}


def get_case_provider_config(case_id: str) -> CaseProviderConfig:
    """Return provider configuration for a case.
    
    Args:
        case_id: Case identifier.
        
    Returns:
        CaseProviderConfig for the specified case.
        
    Raises:
        ValueError: If providers are not configured for the case.
    """
    try:
        return _CASE_PROVIDER_CONFIG[case_id]
    except KeyError as exc:
        raise ValueError(f"Providers not configured for case '{case_id}'") from exc


def get_provider_chain(case_id: str, channel: str) -> List[ProviderSettings]:
    """Return chain of primary and fallback providers for a channel.
    
    Args:
        case_id: Case identifier.
        channel: Provider channel ('dialogue' or 'reviewer').
        
    Returns:
        List of ProviderSettings in order of attempt.
        
    Raises:
        ValueError: If case or channel is unknown.
    """
    config = get_case_provider_config(case_id)
    try:
        provider_config: ProviderConfig = getattr(config, channel)
    except AttributeError as exc:
        raise ValueError(f"Unknown provider channel '{channel}' for case '{case_id}'") from exc
    return provider_config.chain()
