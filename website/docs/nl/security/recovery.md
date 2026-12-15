# Herstel als je buitengesloten bent

Passkey kwijt? Telefoon kapot, YubiKey verloren? Er zijn drie wegen terug, van makkelijk tot laatste redmiddel.

## 1. Gebruik je reservesleutel

Daarom registreer je twee goedkeurder-sleutels. Log in met de reserve, verwijder onder **Mijn account → Passkeys** de
verloren sleutel en voeg een nieuwe toe (**Passkey toevoegen**, vink **Ook als goedkeurder gebruiken** aan).

## 2. Inloggen met een herstelcode

1. Klik op de inlogpagina op **Herstelcode gebruiken**.
2. Vul je gebruikersnaam, je wachtwoord en een van je herstelcodes in, en klik op **Inloggen met herstelcode**.
3. Je komt op **Beveilig je account**: voeg eerst een nieuwe passkey toe. Tot dat gebeurd is, werkt er niets anders.
4. Verwijder daarna onder **Mijn account → Passkeys** de verloren sleutel en maak nieuwe herstelcodes.

Elke code werkt één keer. Alle beheerders krijgen een mail dat er een herstelcode is gebruikt, met het adres waarvandaan.
Was jij het niet? Zet de [noodstop](kill-switch.md) aan en reset de passkeys op de server (hieronder).

!!! note "Al je goedkeurder-sleutels kwijt?"
    Met een herstelcode kom je binnen, maar een nieuwe sleutel wordt alleen goedkeurder als een goedkeurder-sleutel
    die je hebt dat bevestigt. Ben je al je goedkeurder-sleutels kwijt, gebruik dan `reset-passkeys` op de server
    (hieronder). Daarna wordt je volgende passkey weer goedkeurder. Tot je die toevoegt, worden goedkeuringen niet
    ondertekend: doe het dus meteen.

## 3. De opdrachtregel op de server

Wie root is op de Stackpilot-server, kan altijd weer binnenkomen. Dat is bewust: de server is de enige plek waar een AI
niet bij kan. Log in op de server (SSH of de Proxmox-console van de container) en voer de opdrachten uit met `sudo`:

```bash
sudo mmn-ctl security <opdracht> [argument]
```

`mmn-ctl` draait het programma `mmn` als de Stackpilot-gebruiker met de juiste instellingen. Elke opdracht komt in de
auditlog, en de meeste sturen ook een mail naar de beheerders.

| Opdracht | Wat het doet |
| --- | --- |
| `status` | Toont of de strenge modus aan staat, het aantal goedkeurder-sleutels, of passkeys verplicht zijn, de instelling alleen-hardware, de noodstop en het registratievenster. |
| `list-passkeys <gebruiker>` | Toont de passkeys van een gebruiker (goedkeurder of niet, gesynchroniseerd of aan het apparaat gebonden, aangemaakt, laatst gebruikt) en hoeveel herstelcodes er nog over zijn. |
| `reset-passkeys <gebruiker>` | Verwijdert **alle** passkeys en herstelcodes van een gebruiker en meldt die overal af. Bij de volgende inlog registreert die een nieuwe passkey. |
| `recovery-codes <gebruiker>` | Print 10 nieuwe herstelcodes voor een gebruiker. De oude werken niet meer. |
| `kill-switch on` | Zet de noodstop aan. |
| `kill-switch off` | Zet de noodstop **meteen** uit, zonder passkey of bedenktijd. |
| `unlock-ai [uren]` | Ontgrendelt **alle** AI-koppelingen en heft hun vergrendeling op, standaard voor 4 uur (1 tot 24). Alleen voor noodgevallen. |
| `open-registration [minuten]` | Opent de registratie van nieuwe AI-apps, standaard voor 10 minuten. |
| `require-passkeys on\|off` | Of beheerders een passkey moeten hebben. Laat dit **aan**. |

Voorbeelden:

```bash
# Hoe staat het ervoor?
sudo mmn-ctl security status

# Welke passkeys heeft de gebruiker admin?
sudo mmn-ctl security list-passkeys admin

# Alle sleutels kwijt: opnieuw beginnen met een nieuwe passkey
sudo mmn-ctl security reset-passkeys admin

# Nieuwe herstelcodes (meteen veilig bewaren)
sudo mmn-ctl security recovery-codes admin

# Alle AI stoppen vanaf de server, en later weer uitzetten
sudo mmn-ctl security kill-switch on
sudo mmn-ctl security kill-switch off

# Alle AI-koppelingen 2 uur ontgrendelen
sudo mmn-ctl security unlock-ai 2

# De registratie van een nieuwe AI-app 15 minuten openen
sudo mmn-ctl security open-registration 15
```

!!! warning "Beveilig de server zelf"
    Omdat root op de server alles kan resetten, moet je die toegang goed bewaken: SSH alleen met sleutels, geen
    inloggen met wachtwoord, en toegang tot de Proxmox-host en de console alleen voor jou.
