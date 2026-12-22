"""Coins in Platino Crypto (December 2026): the largest by market value, without stablecoins,
wrapped or staked copies and gold tokens. (ticker, name, Yahoo symbol). Groups show in the app as chips."""

GROUPS = {
    "NET": [
        ("BTC", "Bitcoin", "BTC-USD"), ("ETH", "Ethereum", "ETH-USD"), ("BNB", "BNB", "BNB-USD"),
        ("SOL", "Solana", "SOL-USD"), ("TRX", "TRON", "TRX-USD"), ("ADA", "Cardano", "ADA-USD"),
        ("AVAX", "Avalanche", "AVAX-USD"), ("SUI", "Sui", "SUI20947-USD"), ("NEAR", "NEAR Protocol", "NEAR-USD"),
        ("DOT", "Polkadot", "DOT-USD"), ("HBAR", "Hedera", "HBAR-USD"), ("GRAM", "Gram (was Toncoin)", "TON11419-USD"),
        ("ICP", "Internet Computer", "ICP-USD"), ("ALGO", "Algorand", "ALGO-USD"), ("ETC", "Ethereum Classic", "ETC-USD"),
        ("ARB", "Arbitrum", "ARB11841-USD"), ("MNT", "Mantle", "MNT27075-USD"), ("CC", "Canton", "CC37263-USD"),
        ("POL", "Polygon", "POL28321-USD"),
    ],
    "PAY": [
        ("XRP", "XRP", "XRP-USD"), ("XLM", "Stellar", "XLM-USD"), ("LTC", "Litecoin", "LTC-USD"),
        ("BCH", "Bitcoin Cash", "BCH-USD"), ("ZEC", "Zcash", "ZEC-USD"), ("XMR", "Monero", "XMR-USD"),
    ],
    "APP": [
        ("HYPE", "Hyperliquid", "HYPE32196-USD"), ("LINK", "Chainlink", "LINK-USD"), ("UNI", "Uniswap", "UNI7083-USD"),
        ("AAVE", "Aave", "AAVE-USD"), ("ENA", "Ethena", "ENA-USD"), ("ONDO", "Ondo", "ONDO-USD"),
        ("QNT", "Quant", "QNT-USD"), ("TAO", "Bittensor", "TAO22974-USD"), ("RENDER", "Render", "RENDER-USD"),
        ("WLD", "Worldcoin", "WLD-USD"), ("JUP", "Jupiter", "JUP29210-USD"),
        ("LEO", "UNUS SED LEO", "LEO-USD"), ("CRO", "Cronos", "CRO-USD"), ("OKB", "OKB", "OKB-USD"),
    ],
    "MEME": [
        ("DOGE", "Dogecoin", "DOGE-USD"), ("SHIB", "Shiba Inu", "SHIB-USD"), ("PEPE", "Pepe", "PEPE24478-USD"),
        ("PUMP", "Pump.fun", "PUMP36507-USD"),
    ],
}

# Yahoo rounds these to 6 decimals, which ruins their % moves: use Coinbase's daily prices instead.
COINBASE = {"SHIB-USD": "SHIB-USD", "PEPE24478-USD": "PEPE-USD"}
