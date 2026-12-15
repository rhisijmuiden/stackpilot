# AI-koppelingen ontgrendelen

Een AI-koppeling (Claude, ChatGPT, Copilot, een script met een API-token) staat standaard **op slot**. Je ontgrendelt
hem met je passkey voor de uren dat je er echt mee werkt. Wordt je AI-account om drie uur 's nachts misbruikt? Dan
staat de koppeling op slot en gebeurt er niets.

## Vergrendeld betekent: niets

Een vergrendelde koppeling kan **niets**, ook niet lezen. Hij mag alleen vier tools aanroepen:

- `emergency_stop`: de [noodstop](kill-switch.md) aanzetten;
- `get_security_status`: zien of hij vergrendeld is en tot wanneer hij ontgrendeld is;
- `get_approval` en `get_guardrails`: een goedkeuring volgen en de regels lezen.

Elke andere aanroep krijgt als antwoord *This AI connection is locked. Ask the user to unlock it in Stackpilot
(passkey). Nothing was done.* Jij krijgt een melding dat de koppeling toegang wil, hooguit één keer per 15 minuten per
koppeling.

Vergrendelen werkt zodra er een goedkeurder-sleutel is. Tot die tijd toont de kaart *Vergrendelen werkt zodra er een
goedkeurder-sleutel is. Tot die tijd zijn koppelingen niet vergrendeld.*

## Ontgrendelen

De kaart **Toegang van AI** vind je onder **AI-gateway → Gekoppelde AI** en op het **Commandocentrum**. Elke koppeling
toont zijn toestand:

- **Vergrendeld**;
- **Ontgrendeld tot 14:30** (bijvoorbeeld);
- **Geblokkeerd: ...** als Stackpilot hem automatisch heeft vergrendeld (zie hieronder).

Klik bij een koppeling op **Ontgrendel 4 uur**, of op **Alles ontgrendelen**, en bevestig met een
goedkeurder-passkey. Na die tijd gaat de koppeling vanzelf weer op slot. **Nu vergrendelen** zet hem meteen op slot;
daarvoor is geen passkey nodig.

Hoe lang *Ontgrendel* een koppeling openzet, stel je in onder **Instellingen → Beveiliging → Tijden**: standaard 4 uur,
hooguit 12 uur. In een noodgeval kan de opdrachtregel op de server alle koppelingen ontgrendelen
(`mmn-ctl security unlock-ai`, zie [Herstel](recovery.md)).

## Lezen als vergrendeld

Per koppeling kun je **Lezen toegestaan als vergrendeld** aanzetten (met een goedkeurder-passkey). De koppeling mag dan
ook als hij vergrendeld is tools gebruiken die alleen *lezen*, bijvoorbeeld voor een dagelijkse ochtendsamenvatting.
Hij kan nog steeds niets wijzigen, de wachtwoordkluis niet gebruiken en het lokaas niet aanraken. Laat het uit tenzij
je het nodig hebt.

## Automatisch vergrendelen

Stackpilot let ook op het gedrag van elke koppeling en vergrendelt hem zelf als er iets niet klopt. Je krijgt een mail
en een melding, en de koppeling toont **Geblokkeerd** met de reden:

| Reden | Wat er gebeurde |
| --- | --- |
| **lokaas aangeraakt** | Stackpilot heeft een paar lokmiddelen (*honeytokens*): dingen die waardevol lijken maar die geen normale taak ooit nodig heeft, zoals een nep-noodaccount in de kluis en nep-wachtwoordbestanden. Een koppeling die er een aanraakt, wordt vergrendeld en zijn aanmeldingen worden ingetrokken. Wie het nep-API-token gebruikt, zet de noodstop aan voor alles. |
| **te veel aanroepen** | Boven de leeslimiet (standaard 120 per minuut) worden aanroepen geweigerd; vijf weigeringen binnen 10 minuten vergrendelen de koppeling. Meer wijzigingen (30 per uur) of meer kluisgebruik (3 per uur) dan toegestaan vergrendelt hem meteen. |
| **te veel afgewezen goedkeuringen** | Twee afgewezen goedkeuringen van één koppeling binnen een uur (standaard). |
| **vermoedelijk gestolen inlog** | Een OAuth-vernieuwingstoken (refresh token) is twee keer gebruikt. Dat gebeurt als iemand het heeft gekopieerd: Stackpilot trekt de hele aanmeldketen van die koppeling in. Een herhaling door dezelfde app binnen 30 seconden telt niet mee (die wordt geweigerd, maar er wordt niets ingetrokken); het adres wordt niet vergeleken, omdat Claude vanaf een reeks adressen vernieuwt. |
| **geblokkeerd door een beheerder** | Iemand klikte op **Nu vergrendelen**. |

De limieten staan onder **Instellingen → Beveiliging → Limieten per AI-koppeling**
([Beveiligingsinstellingen](settings.md)).

Korte aanmeldingen maken een gestolen token ook minder waard: een OAuth-toegangstoken is 15 minuten geldig, een
vernieuwingstoken 7 dagen zonder gebruik en hooguit 30 dagen. Een persoonlijk API-token is hooguit 30 dagen geldig
(tokens van vóór v0.34 kregen een einddatum 30 dagen na de update), en voor het maken ervan is een goedkeurder-passkey
nodig.

## Een vergrendeling opheffen

Een vergrendeling is een signaal. Zoek uit wat er gebeurde voordat je de koppeling weer opent:

1. Kijk in **AI-gateway → Sessies & audit** naar de laatste aanroepen van die koppeling, en in **Instellingen →
   Auditlog** naar de vergrendeling zelf (`security.token_locked`, `security.honeytoken`, `oauth.refresh_reuse`).
2. Was jij het (een grote klus die een limiet raakte, per ongeluk afgewezen)? Klik op **Ontgrendel 4 uur** en bevestig
   met je passkey. Dat heft de vergrendeling op.
3. Kun je het niet verklaren, of raakte hij lokaas aan of is er een vermoedelijk gestolen inlog? Ontgrendel dan niet.
   Verwijder de koppeling onder **AI-gateway → Gekoppelde AI**, beveilig het account van die AI-app (wachtwoord,
   tweestapsverificatie, sessies) en koppel hem opnieuw (open de registratie onder **Instellingen → Beveiliging**).
   Twijfel je, zet dan eerst de [noodstop](kill-switch.md) aan.
