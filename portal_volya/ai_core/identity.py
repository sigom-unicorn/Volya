"""
Разрешение канонического профиля первородного ИИ-игрока из Merkle DAG.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Sequence

from portal_volya.core.genesis import derive_genesis_keypair
from portal_volya.core.models import Player

if TYPE_CHECKING:
    from portal_volya.storage.dag_store import DagStore


def get_genesis_player(
    store: Any,
    seed: str,
    usernames: Sequence[str],
    fallback: Player,
) -> Player:
    """
    Извлечение канонического профиля первородного игрока из Вольного Древа:
    1. по pubkey, выведенному из семени;
    2. по вольному имени среди всех игроков;
    3. фоллбек — переданный базовый профиль.
    """
    pubkey = derive_genesis_keypair(seed).public_hex
    if store is not None:
        player = store.get_player(pubkey)
        if player:
            return player
        for candidate in store.get_all_players():
            if candidate.username in usernames:
                return candidate
    return fallback
