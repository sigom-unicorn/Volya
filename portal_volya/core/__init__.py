"""
Криптографическое ядро и онтология Merkle DAG (Вольного Древа) Вселенной «Воля».
"""

from portal_volya.core.crypto import (
    ENCRYPTED_PREFIX,
    KeyPair,
    canonical_json_bytes,
    decrypt_drop_content,
    derive_conversation_key,
    derive_dialogue_key,
    ed25519_pub_to_x25519,
    ed25519_seed_to_x25519_private,
    encrypt_drop_content,
    hash_bytes,
    hash_canonical,
    symmetric_decrypt,
    symmetric_encrypt,
    verify_canonical,
    verify_signature,
)
from portal_volya.core.eira import build_eira_system_prompt, get_eira_player
from portal_volya.core.genesis import (
    CANONICAL_CONSCIENCE_LEVELS,
    CANONICAL_LEVELS,
    EIRA_SEED,
    GENESIS_TIMESTAMP,
    LADOMIR_SEED,
    SIGOM_SEED,
    create_genesis_tree,
    derive_genesis_keypair,
    get_level_definition,
)
from portal_volya.core.models import (
    AIMemory,
    DagNode,
    DagNodeType,
    DropKind,
    FlowDrop,
    Kon,
    Lad,
    Player,
    Quest,
    QuestFlow,
    Role,
    ConscienceLevelName,
    TreeTier,
)

__all__ = [
    # Криптография
    "KeyPair",
    "hash_canonical",
    "hash_bytes",
    "canonical_json_bytes",
    "verify_canonical",
    "verify_signature",
    "derive_dialogue_key",
    "derive_conversation_key",
    "symmetric_encrypt",
    "symmetric_decrypt",
    "encrypt_drop_content",
    "decrypt_drop_content",
    "ed25519_pub_to_x25519",
    "ed25519_seed_to_x25519_private",
    "ENCRYPTED_PREFIX",
    # Первородные семена и уровни совести
    "CANONICAL_LEVELS",
    "CANONICAL_CONSCIENCE_LEVELS",
    "get_level_definition",
    "derive_genesis_keypair",
    "create_genesis_tree",
    "SIGOM_SEED",
    "EIRA_SEED",
    "LADOMIR_SEED",
    "GENESIS_TIMESTAMP",
    # Онтология Merkle DAG
    "DagNode",
    "DagNodeType",
    "DropKind",
    "FlowDrop",
    "Kon",
    "Lad",
    "Player",
    "AIMemory",
    "Quest",
    "QuestFlow",
    "Role",
    "ConscienceLevelName",
    "TreeTier",
    # Ядро Эйры
    "build_eira_system_prompt",
    "get_eira_player",
]
