import re
from datetime import datetime

EVM_PATTERN = re.compile(r'(?<![a-zA-Z0-9])(0x[a-fA-F0-9]{40})(?![a-zA-Z0-9])')
SOL_PATTERN = re.compile(r'(?<![a-zA-Z0-9/:.])([1-9A-HJ-NP-Za-km-z]{32,44})(?![a-zA-Z0-9/:.=])')

FALSE_POSITIVES = {
    "solana", "bitcoin", "ethereum", "phantom", "raydium", "jupiter",
    "orca", "marinade", "serum", "mango", "bonk", "tensor", "metaplex",
    "kamino", "marginfi", "drift", "pyth", "switchboard", "wormhole",
    "jito", "helius", "birdeye", "dexscreener", "uniswap", "pancakeswap",
    "sushiswap", "aave", "compound", "opensea", "blur", "magiceden",
}


def extract_cas(text: str) -> list[str]:
    if not text:
        return []

    cas = []

    for match in EVM_PATTERN.finditer(text):
        cas.append(match.group(1))

    for match in SOL_PATTERN.finditer(text):
        ca = match.group(1)
        if ca.lower() in FALSE_POSITIVES:
            continue
        if len(ca) >= 32:
            cas.append(ca)

    return list(set(cas))


def get_chain(ca: str) -> str:
    return "EVM" if ca.startswith("0x") else "SOL"


def get_chain_emoji(ca: str) -> str:
    return "🔷" if ca.startswith("0x") else "🟣"


def format_ca_alert(ca: str, sender_username: str, sender_name: str, group_name: str, original_text: str = "") -> str:
    chain = get_chain(ca)
    emoji = get_chain_emoji(ca)
    now = datetime.now().strftime("%H:%M:%S %d/%m/%Y")

    msg = (
        f"🚀 **NEW CA DETECTED**\n"
        f"━━━━━━━━━━━━━━━━━━━━━━\n"
        f"📋 `{ca}`\n"
        f"{emoji} **Chain:** {chain}\n"
        f"👤 **From:** @{sender_username} ({sender_name})\n"
        f"💬 **Group:** {group_name}\n"
        f"🕐 **Time:** {now}\n"
        f"━━━━━━━━━━━━━━━━━━━━━━\n"
    )

    if original_text:
        preview = original_text[:250]
        if len(original_text) > 250:
            preview += "..."
        msg += f"\n💬 **Context:**\n{preview}\n"

    msg += (
        f"\n🔗 [Dexscreener](https://dexscreener.com/solana/{ca})"
        f" · [Buy on BasedBot](https://t.me/based_eth_bot?start=r_cielo_b_{ca})"
        f" · [DYOR](https://x.com/search?q={ca}&src=typed_query)"
    )

    return msg