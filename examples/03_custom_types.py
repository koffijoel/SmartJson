"""Teach SmartJson a type it does not know, rename fields, hide secrets."""
from dataclasses import dataclass
from decimal import Decimal

import smartjson


@dataclass(frozen=True)
class Money:
    amount: Decimal
    currency: str


@smartjson.encoder(Money)
def money_to_json(m):
    return f"{m.amount} {m.currency}"


@smartjson.decoder(Money)
def money_from_json(text):
    amount, currency = text.split()
    return Money(Decimal(amount), currency)


@dataclass
class Account:
    owner: str
    balance: Money
    api_key: str = smartjson.field(exclude=True, default="")       # never written
    iban: str = smartjson.field(alias="IBAN", default="")          # custom key


acc = Account("Ada", Money(Decimal("1250.00"), "EUR"), api_key="secret", iban="FR76...")
text = smartjson.dumps(acc)
print(text)                     # {"owner": "Ada", "balance": "1250.00 EUR", "IBAN": "FR76..."}
print(smartjson.loads(text, Account))
