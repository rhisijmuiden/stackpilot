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

Klik bij een koppeling op **Ontgrendelen…**, of op **Alles ontgrendelen**. Kies hoe lang: van 30 minuten tot 24 uur,
of **Tot…** een tijdstip naar keuze. Bevestig met een goedkeurder-passkey. Na die tijd gaat de koppeling vanzelf weer
op slot. **Nu vergrendelen** zet hem meteen op slot; daarvoor is geen passkey nodig.

De duur die vooraf gekozen staat, is de standaard onder **Instellingen → Beveiliging → Tijden** (24 uur); langer dan het
maximum daar (hooguit 24 uur) kan niet.

### Werksessie: één passkey voor de hele ontgrendeling

**Werksessie** staat in het ontgrendelvenster standaard aangevinkt. Daarmee volgt elke beschermde actie op de
[bodem](index.md) (commando's, herstellen, herstarten, updates, verwijderen, firewall, kluis, deuren, ...) de hele
ontgrendeling je beleid, zonder passkey per actie. Eén passkey dekt het hele tijdvak, zodat nachtwerk niet halverwege
stilvalt.

- Hij duurt zo lang als de ontgrendeling (tot 24 uur); onder **Instellingen → Beveiliging → Tijden** kun je een
  kortere grens zetten.
- Kies voor welke klanten hij geldt: alle klanten (standaard) of een paar.
- Onder **Instellingen → Beveiliging → Passkey per actie houden** vink je soorten aan die tijdens een werksessie toch
  elke keer je passkey vragen: kluis, deuren, Microsoft 365-accounts, blijvende automatisering (geplande taken,
  deployments, runbooks, herstelregels) en Stackpilot zelf (mail, meldingen, koppelcodes, updates). Standaard staat
  niets aan.

De koppeling toont het label **Werksessie tot 15:00**. De sessie stopt eerder als je de koppeling vergrendelt, als
Stackpilot hem automatisch vergrendelt (lokaas, hergebruikt vernieuwingstoken, limieten), of met de noodstop.
Goedkeuringen die je eigen beleid vraagt (bijvoorbeeld buiten het onderhoudsvenster) blijven gelden. Je passkey
ondertekent de hele keuze (duur, klanten) en het auditlog bewaart hem.

Wie deze AI-koppeling tijdens de sessie heeft, kan op die klanten alles wat je beleid toestaat. In een noodgeval kan de
opdrachtregel op de server alle koppelingen ontgrendelen (`mmn-ctl security unlock-ai`, zie [Herstel](recovery.md)).

## Eén passkey in de app

Hetzelfde geldt voor wat je zelf in de app doet. Na één goedkeurder-passkey (inloggen ermee, of de eerste beschermde
actie) gaan de andere beschermde acties van die inlog zonder nieuwe passkey: handmatige updates, herstarten,
herstellen, de console enzovoort. **Instellingen → Beveiliging → Tijden → Eén passkey geldt in je sessie voor** bepaalt
hoe lang (standaard 24 uur, 0 = passkey per actie); je inlog zelf eindigt na 24 uur. De noodstop, AI ontgrendelen,
passkeys, gebruikers, tokens, de beveiligingsinstellingen en automatisering opslaan (die je passkey moet ondertekenen)
vragen altijd een eigen passkey.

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
2. Was jij het (een grote klus die een limiet raakte, per ongeluk afgewezen)? Klik op **Ontgrendelen…** en bevestig
   met je passkey. Dat heft de vergrendeling op.
3. Kun je het niet verklaren, of raakte hij lokaas aan of is er een vermoedelijk gestolen inlog? Ontgrendel dan niet.
   Verwijder de koppeling onder **AI-gateway → Gekoppelde AI**, beveilig het account van die AI-app (wachtwoord,
   tweestapsverificatie, sessies) en koppel hem opnieuw (open de registratie onder **Instellingen → Beveiliging**).
   Twijfel je, zet dan eerst de [noodstop](kill-switch.md) aan.
