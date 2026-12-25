# Overzicht beveiliging

Stackpilot kan commando's uitvoeren op de servers van je klanten, de wachtwoordkluis lezen, firewalls aanpassen en
deuren openen. Dat maakt het een aantrekkelijk doelwit. In dit deel lees je hoe Stackpilot ervoor zorgt dat **alleen
jij** een gevaarlijke actie kunt vrijgeven, ook als iemand anders via jouw AI met Stackpilot praat.

## Waarom: je AI-account bewijst niet dat jij het bent

Als Claude, ChatGPT of Copilot met Stackpilot praat, ziet Stackpilot een koppeling met een token. Neemt iemand je
AI-account over, of misleidt iemand je AI met verborgen opdrachten in een ticket, een logregel of een bestand, dan ziet
die koppeling er **precies hetzelfde** uit als wanneer jij hem gebruikt: dezelfde app, hetzelfde token, dezelfde
netwerkadressen. Stackpilot kan "jij via Claude" niet onderscheiden van "een aanvaller via jouw Claude".

Daarom probeert Stackpilot de AI niet beter te herkennen, maar geldt:

- **Een AI-koppeling heeft nooit genoeg macht om zelf schade te doen.** Alles wat gevaarlijk is, wacht op jouw passkey.
- **AI-koppelingen staan standaard op slot.** Je ontgrendelt ze met je passkey voor een paar uur, als je ermee werkt.
- **Een passkey kan niet via je AI-account worden overgenomen.** Hij staat op je beveiligingssleutel, telefoon of
  computer en vraagt om je vingerafdruk of pincode.

Een gekaapt AI-account kan dan wel vragen, maar niets doen: zonder jouw fysieke sleutel gebeurt er niets gevaarlijks.

## De vier regels

Deze regels zitten vast in de code. Geen instelling, beleid, API-aanroep, AI-tool of beheerderstoken kan ze uitzetten.

1. **De mens beslist, altijd.** Een vaste lijst beschermde acties (de *bodem*, hieronder) vraagt altijd om een
   ondertekende goedkeuring. Beleid kan ze blokkeren, nooit toestaan. Alleen een nieuwe versie van Stackpilot kan die
   lijst veranderen, en ook het installeren van een nieuwe versie vraagt om je passkey.
2. **Een goedkeuring is een handtekening, geen klik.** Je passkey ondertekent een vingerafdruk (hash) van de exacte
   actie: de tool, elk argument, de klanten, de AI-koppeling die het vroeg en het tijdstip. Verandert er één teken aan
   de opdracht, dan klopt de handtekening niet meer. Vlak voordat de actie draait, controleert Stackpilot de
   handtekening opnieuw.
3. **Stoppen is makkelijk, weer starten is moeilijk.** Iedereen en alles mag de [noodstop](kill-switch.md) aanzetten:
   jij, een link in een mail, zelfs de AI zelf. Alleen jij kunt hem uitzetten, met je passkey en na een bedenktijd.
4. **De plek die het werk doet, controleert zelf.** Nu controleert de Stackpilot-server de handtekening met de
   opgeslagen publieke sleutel voordat een goedgekeurde actie draait; een goedkeuring zonder geldige handtekening
   mislukt. In een volgende fase controleert de agent op de machine je handtekening zelf, zodat zelfs een volledig
   overgenomen Stackpilot-server geen destructieve opdracht meer kan uitvoeren.

## Wat beschermd is (de bodem)

Voor deze acties is altijd een goedkeuring nodig die met een goedkeurder-passkey is ondertekend, wat je beleid ook
zegt:

| Gebied | Acties |
| --- | --- |
| Alles wat destructief is | Elke tool met risiconiveau **destructief** (commando's, verwijderen, herstarten, terugzetten, ...). Tijdens een [werksessie](ai-connections.md#werksessie-een-passkey-voor-de-hele-ontgrendeling) volgt de hele bodem je beleid. |
| Code uitvoeren | `run_command`, `run_in_container` (tenzij er een [werksessie](ai-connections.md#werksessie-een-passkey-voor-de-hele-ontgrendeling) open staat), `install_community_script`, `run_scheduled_task` (bij taken met een eigen commando), `run_deployment` (als de deployment niet ondertekend is of sindsdien gewijzigd) |
| Automatisering die later draait | `save_scheduled_task`, `save_deployment`, `save_runbook`, `save_remediation_rule` |
| Gegevens | `copy_data`, `restore_files` |
| Wachtwoordkluis | `reveal_credential`, `run_with_credential`, `save_credential` |
| Toegang tot machines | `create_pairing_code`, `update_node_agent` |
| Netwerk en firewall | `add_firewall_rule`, `set_firewall`, `delete_firewall_rule`, `set_guest_access`, `apply_network_changes`, `revert_network_changes` |
| Mail en meldingen | `update_mail_settings`, `update_customer_notifications` |
| Stackpilot zelf | `install_update`, `set_update_channel` |
| Microsoft 365 en deuren | `m365_user_action`, `unlock_door`, `set_door_lock_rule` |
| MCP-hub | Elke tool van een gekoppelde MCP-server met een ander risiconiveau dan *lezen* |

Een aanroep met `dry_run` blijft *lezen*: de AI kan je altijd eerst laten zien wat hij zou doen.

Onder **AI-gateway → Beleid & tools → Beleid & guardrails** hebben deze tools een slotje en het label *beschermd*.
Een regel die ze probeert toe te staan, valt weg als je opslaat.

Ook in de app zelf vragen dezelfde soort wijzigingen om **Bevestig met je passkey**: beleid, gebruikers, tokens en
AI-koppelingen, pairing-codes, mailinstellingen, app-updates, firewallwijzigingen, agent-updates, geplande taken met
een eigen commando, deployments, runbooks en herstelregels. Je bevestiging geldt alleen voor die ene actie, met precies
die gegevens, en vervalt na twee minuten.

!!! info "Gevoelige bestanden worden geweigerd"
    Naast de bodem weigeren de agents en de Stackpilot-server gevoelige plekken te lezen, te kopiëren of te
    overschrijven bij een restore: de eigen gegevens en sleutels van Stackpilot, `/etc/shadow`, SSH-sleutels, private
    sleutels, sleutels van Proxmox en de agents, de wachtwoorddatabases van Windows en opgeslagen wachtwoorden van
    browsers. Het antwoord is dan *refused: sensitive path*. Geen instelling kan die lijst ruimer maken.

## Wanneer gaat het in?

De beveiliging wordt streng zodra de eerste **goedkeurder-sleutel** bestaat (zie
[Passkeys en goedkeurders](passkeys.md)). Vanaf dat moment:

- moet elke goedkeuring van een beschermde actie ondertekend zijn;
- staan AI-koppelingen op slot tot je ze ontgrendelt;
- kan niets in de app dat nog uitzetten. Alleen de opdrachtregel op de server kan dat
  ([Herstel als je buitengesloten bent](recovery.md)).

Tot die tijd staat er op elke pagina een rode balk: *Nog geen goedkeurder-sleutel: goedkeuringen worden nog niet
ondertekend.* Voeg je sleutel meteen toe.

## In dit deel

- [Passkeys en goedkeurders](passkeys.md): je eerste passkey, herstelcodes, goedkeurder-sleutels en inloggen.
- [Goedkeuren met je passkey](approving.md): wat je ziet en wat je ondertekent.
- [AI-koppelingen ontgrendelen](ai-connections.md): toegang op het moment zelf en automatisch vergrendelen.
- [Noodstop](kill-switch.md): alle AI in één keer stoppen.
- [Beveiligingsinstellingen](settings.md): netwerken, registratie van nieuwe AI-apps en limieten.
- [Herstel als je buitengesloten bent](recovery.md): herstelcodes en de opdrachtregel op de server.
- [Ondertekende automatisering](signed-automation.md): geplande taken, deployments, runbooks en herstelregels.
