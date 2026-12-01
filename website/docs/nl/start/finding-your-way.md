# Je weg vinden

## De bovenbalk

De donkere balk bovenaan is er altijd:

- **Klantkiezer.** Kies een klant en de hele app toont alleen nog die klant: elke lijst, pagina en telling. De kiezer
  en het menu krijgen de kleur van de klant, zodat je altijd ziet in welke klant je werkt. Elke klant in de lijst toont
  zijn machines, of UniFi gekoppeld is en wat aandacht nodig heeft.
- **Zoeken** (++ctrl+k++ of ++cmd+k++). Typ een deel van de naam van een pagina, klant of machine en ga er direct heen.
- **Actie nodig.** Alles wat op je wacht in één lijst: AI-acties die goedkeuring nodig hebben, tickets zonder antwoord,
  runbooks die op invoer wachten, uptimecontroles die down zijn, certificaten die verlopen, VPN-tunnels die down zijn,
  firewallwijzigingen om te bekijken, Microsoft 365-risico's, waarschuwingen in de wijzigingskalender en contracten die
  aandacht vragen. Klik op een regel om er direct heen te gaan. Staat er niets, dan zegt de knop **Alles rustig**.
- **Bekijk als klant** (beheerders). Opent het klantportaal van de gekozen klant precies zoals de klant het ziet,
  alleen-lezen.
- **Versienummer.** Opent **Info & updates**.
- **Accountmenu.** Taal, licht of donker, **Weergave** (Compact of Ruim) en uitloggen.

## Het menu links

Het menu heeft twee delen: een smalle balk met de **gebieden** en daarnaast een paneel met de **pagina's** van het
gebied waar je bent. Zo zie je altijd waar je bent, ook op een klein scherm.

| Gebied | Pagina's |
| --- | --- |
| **Vandaag** | Commandocentrum, Lopende taken, Ochtendsamenvatting, Tickets |
| **Klanten** | De gekozen klant (klantoverzicht), Alle klanten |
| **Infra** (Infrastructuur) | Proxmox, Servers, Werkplekken, Netwerk (UniFi), Microsoft 365 |
| **Beheer** | Back-ups, Updates & patches, Monitoring (met Uptime & SLA), Beveiliging (certificaten, firewall, VPN), Wijzigingen |
| **Auto** (Automatisering) | Runbooks, Geplande taken, Automatisch herstel, Software & uitrol (Repositories, Deployments) |
| **AI** (AI-gateway) | Goedkeuringen, Gekoppelde AI (verbindingen, API-tokens, MCP hub), Beleid & tools, Sessies & audit |
| **Kennis** | Documentatie, Wachtwoordkluis, Kosten & licenties |
| **Instellingen** (onderaan) | Algemeen, Gebruikers, Koppelingen, Mailserver, Meldingen, App-back-ups, Klantportaal, Webserver & proxy, Auditlog, Mijn account |
| **Help** (onderaan) | De help in de app |

- Een pagina met onderdelen (zoals Proxmox of Servers) toont die onderdelen eronder zodra je erop staat.
- Klik je op een gebied, dan kom je terug op de pagina waar je daar het laatst was.
- Het paneel klap je in met de knop **«** of de toets <kbd>[</kbd>. Dan blijft alleen de balk over en krijgt de
  inhoud meer ruimte. Klik op een gebied of druk weer op <kbd>[</kbd> om het terug te halen. Stackpilot onthoudt
  de stand.
- Getallen op de balk tellen op wat er in dat gebied op je wacht.
- Boven elke pagina staat een **kruimelpad** (bijvoorbeeld *Infrastructuur › Servers › Logs zoeken*).

### Per klant alleen wat er is ingericht

Werk je in een klant, dan verbergt het menu de pagina's die bij die klant niets tonen: Proxmox, Servers, Werkplekken,
Netwerk (UniFi), Microsoft 365, Updates & patches en Software & uitrol verschijnen pas als er iets van is. Onderaan het
paneel staat dan een link als **Werkplekken koppelen**, die naar het klantoverzicht gaat. Daar staat onder
**Nog niet gekoppeld** per onderdeel één knop om het in te richten. Kies je **Alle klanten**, dan zie je alles weer.

### Compact of Ruim

Standaard is de weergave **Compact**: kleinere koppen, minder witruimte en lagere tabelregels, zodat er op een
laptopscherm veel meer past. Wie meer ruimte wil, kiest in het accountmenu onder **Weergave** voor **Ruim**. De keuze
geldt voor de browser waarin je hem maakt.

## Het commandocentrum

![Commandocentrum](../assets/images/command-center-nl.png)

De startpagina laat zien wat op je wacht, wat de AI de afgelopen 24 uur deed, de live AI-activiteit, het MCP-adres met
een kopieerknop, de huidige guardrails en de gezondheid van elke klant. De rode knop **Alle AI-acties pauzeren** is de
noodstop.

## De help in de app

**Help & handleidingen** heeft:

- **Claude, ChatGPT of Copilot koppelen**: de stappen per AI-app, met het MCP-adres van *jouw* installatie al ingevuld.
- **Wat de MCP kan**: elke groep tools, met de scope die nodig is.
- **Een Proxmox-node koppelen**: de installatie van de agent in een paar stappen.
- Korte uitleg over back-ups, updates, Zoraxy en beveiliging.

Deze site gaat dieper en behandelt elk onderdeel van de app.
