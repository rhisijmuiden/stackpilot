# Beveiligingsinstellingen

**Instellingen → Beveiliging** bevat de instellingen die de beveiliging sterker of zwakker maken. Daarom kan alleen een
beheerder met een **goedkeurder**-passkey ze wijzigen: klik bovenaan op **Opslaan met passkey** en bevestig. Een AI of
een gestolen sessie kan hier niets veranderen.

## Goedkeurder-sleutels

Toont of ondertekening verplicht is (**Ondertekening verplicht**, of **Nog niet ondertekend** zolang er geen
goedkeurder-sleutel is), hoeveel goedkeurder-sleutels er zijn, en een link **Sleutels beheren** naar je passkeys.

**Alleen hardwaresleutels als goedkeurder** weigert gesynchroniseerde passkeys (iCloud, Google, wachtwoordbeheerders)
voor goedkeuringen. Registreer eerst twee hardwaresleutels en zet dit daarna aan. Zie
[Passkeys en goedkeurders](passkeys.md#advies-twee-yubikeys).

## MCP-netwerken

De MCP-ingang (`/mcp`, waar je AI mee verbindt) antwoordt alleen vanaf de netwerken in deze lijst. Een verzoek vanaf
een ander adres krijgt `403` nog voordat Stackpilot naar het token kijkt, en komt in de auditlog (`mcp.ip_refused`).
**Een lege lijst betekent: vanaf overal.**

Klik op **Anthropic + privénetwerken** om toe te voegen:

| Netwerk | Wat het is |
| --- | --- |
| `160.79.104.0/21` | Uitgaande adressen die Anthropic publiceert (waar de aanroepen van Claude naar je server vandaan komen) |
| `153.61.208.0/20` | Uitgaande adressen die Anthropic publiceert |
| `10.0.0.0/8`, `172.16.0.0/12`, `192.168.0.0/16` | Privénetwerken (je eigen LAN, VPN) |
| `127.0.0.0/8`, `::1/128` | De server zelf |

Anthropic publiceert zijn adressen op
[platform.claude.com/docs/en/api/ip-addresses](https://platform.claude.com/docs/en/api/ip-addresses). Ze kunnen
veranderen: kijk af en toe op die pagina en werk de lijst bij.

Voeg ook je eigen netwerken toe als je Claude Code, VS Code of scripts vanaf een andere plek gebruikt (bijvoorbeeld het
publieke IP-adres van je kantoor). Voor ChatGPT of een andere AI-app voeg je de adressen toe die die leverancier
publiceert.

!!! danger "Nooit de enige beveiliging"
    Netwerkbinding houdt alleen een **gestolen token** tegen dat ergens anders wordt gebruikt, zoals vanaf een
    willekeurige server op internet. Het houdt **niet** tegen dat iemand je Claude-account overneemt: die komt vanaf
    precies dezelfde adressen van Anthropic als jij, samen met alle andere Claude-gebruikers. Netwerkbinding is een
    extra laag bovenop passkeys, vergrendelde koppelingen en ondertekende goedkeuringen, nooit een vervanging.

Draait Stackpilot achter een reverse proxy, zorg dan dat het het echte adres van de aanroeper ziet: stel de vertrouwde
proxy in onder **Instellingen → Webserver & proxy**. Anders lijkt elk verzoek van de proxy te komen.

## Vertrouwde hosts van AI-apps

AI-apps van deze hosts mogen koppelen zonder dat je eerst de registratie opent. Standaard: `claude.ai` en
`claude.com`. Vul alleen de hostnaam in. Bestaande koppelingen blijven werken als je deze lijst aanpast.

## Nieuwe AI-koppeling

Een nieuwe AI-app registreren is standaard **dicht**, zodat niemand stilletjes een eigen AI-app kan toevoegen. Een
nieuwe koppelen gaat zo:

1. Klik op **Registratie nieuwe AI-koppeling 10 min openen** en bevestig met je passkey. De kaart telt af.
2. Voeg Stackpilot binnen die 10 minuten toe in de AI-app (zie [Je AI koppelen](../ai/connect.md)).
3. Vraagt de AI-app in Stackpilot om toestemming, bevestig dat dan ook met je passkey (*Een AI-app koppelen*).
4. De registratie gaat vanzelf weer dicht. De nieuwe koppeling staat **op slot**: ontgrendel hem als je hem wilt
   gebruiken.

## Limieten per AI-koppeling

Een koppeling die over een limiet gaat, wordt geweigerd of vergrendeld, en jij krijgt een melding
([Automatisch vergrendelen](ai-connections.md#automatisch-vergrendelen)).

| Instelling | Standaard | Boven de limiet |
| --- | --- | --- |
| **Lezen** | 120 per minuut | Aanroepen worden geweigerd; 5 weigeringen in 10 minuten vergrendelen de koppeling |
| **Wijzigingen** | 30 per uur | De koppeling wordt vergrendeld |
| **Kluistoegang** | 3 per uur | De koppeling wordt vergrendeld |
| **Afgewezen goedkeuringen** | 2 per uur | Zoveel afwijzingen vergrendelt de koppeling |

Goedgekeurde acties tellen niet mee voor de limieten.

## Tijden

| Instelling | Standaard | |
| --- | --- | --- |
| **Bedenktijd na hervatten** | 10 minuten | Na de [noodstop](kill-switch.md) gaat AI pas na deze tijd weer aan. Tussendoor kun je annuleren. |
| **Ontgrendelen voor (standaard)** | 24 uur | Hoe lang *Ontgrendel* een AI-koppeling openzet. |
| **Ontgrendelen voor maximaal** | 24 uur | Het langst dat een AI-koppeling ontgrendeld kan blijven (24 uur is ook de bovengrens). |
| **Werksessie duurt maximaal** | 1440 minuten | Grens voor de [werksessie](ai-connections.md#werksessie-een-passkey-voor-de-hele-ontgrendeling); nooit langer dan de ontgrendeling. |
| **Eén passkey geldt in je sessie voor** | 1440 minuten | Na een goedkeurder-passkey hebben de andere beschermde acties van die inlog geen nieuwe nodig ([meer](ai-connections.md#een-passkey-in-de-app)). 0 = passkey per actie. |

## Passkey per actie houden

Soorten die tijdens een werksessie toch elke keer je passkey vragen: kluis, deuren, Microsoft 365-accounts, blijvende
automatisering en Stackpilot zelf. Standaard staat niets aan: één passkey dekt de hele ontgrendeling.

## Wat niet op deze pagina staat

Of beheerders een passkey moeten hebben, staat altijd aan en kun je in de app niet uitzetten. Alleen de opdrachtregel op
de server kan dat (`mmn-ctl security require-passkeys`, zie [Herstel](recovery.md)).
