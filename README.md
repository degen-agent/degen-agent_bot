# Degen Agent

bot that watches crypto callers across all your telegram groups. when they drop a CA, you get it instantly — with chart, buy link and twitter search.

no need to sit in 50 groups refreshing. just tell the bot who to watch and where to send the alerts.

## what it does

you pick the callers you trust. the bot monitors every group you share with them. the second they post a contract address, you get a message like this:

```
🚀 NEW CA DETECTED
━━━━━━━━━━━━━━━━━━━━━━
📋 7GCihgDB8fe6KNjn2MYtkzZnQ...
🟣 Chain: SOL
👤 From: @WhaleCaller
💬 Group: Alpha Calls VIP
🕐 Time: 14:32:07
━━━━━━━━━━━━━━━━━━━━━━
🔗 Dexscreener · Buy on BasedBot · DYOR
```

works with solana and evm chains. detects CAs automatically from any message.

## how to use

1. open the bot on telegram → [@degenagent_bot](https://t.me/degenagent_bot)
2. send `/connect` and link your account (phone + verification code)
3. `/add @caller1 @caller2 @caller3` — add whoever you want to track
4. `/setdest` — pick where you want the alerts (DM or a group)
5. done. sit back and wait for alpha

## commands

| command | what it does |
|---------|-------------|
| `/connect` | link your telegram account |
| `/disconnect` | unlink and delete session |
| `/add @user` | start tracking someone |
| `/remove @user` | stop tracking someone |
| `/remove all` | clear everything |
| `/list` | see who you're tracking |
| `/chatid` | get a group's ID (use in the group) |
| `/setdest` | set where alerts go |
| `/status` | check if everything's running |

## faq

**is it safe?**
the bot creates a read-only session on your account. it only looks at group messages. your DMs, passwords and personal data are never accessed or stored. you can `/disconnect` anytime and the session gets deleted.

**does it work in private groups?**
yes. if you're in the group and the caller is in the group, the bot will catch it.

**what chains does it support?**
solana (base58 addresses) and evm (ethereum, base, arbitrum, bsc — anything with 0x addresses).

**will i get duplicate alerts?**
no. the bot remembers the last 500 CAs and skips repeats.

**can i track multiple callers?**
yes, as many as you want. `/add @user1 @user2 @user3` all at once.

**where can i receive the alerts?**
in the bot DM or in any group where the bot is admin. use `/chatid` in the group to get the ID, then `/setdest <id>` in the bot DM.

## links

- bot: [@degenagent_bot](https://t.me/degenagent_bot)
- twitter: [@degen_agent_](https://x.com/degen_agent_)
- site: [degenagent.tech](https://degenagent.tech/)
