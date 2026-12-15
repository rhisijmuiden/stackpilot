# Goedkeuren met je passkey

Vraagt een AI om een [beschermde actie](index.md#wat-beschermd-is-de-bodem), dan gebeurt er nog niets. De AI krijgt
als antwoord *wacht op goedkeuring*, en jij krijgt een mail en een melding in de app. Jij beslist, en je ondertekent
je besluit met een goedkeurder-passkey.

## Wat je ziet

Open **AI-gateway → Goedkeuringen** en klik op het verzoek. Het goedkeuringsvenster heeft drie delen, van boven naar
beneden:

1. **Wat je goedkeurt**: een samenvatting die *Stackpilot zelf maakt* uit het opgeslagen verzoek: de tool en het
   risiconiveau, het doel, de klanten, welke AI-koppeling het vroeg, wanneer, en (als het gepland is) wanneer het
   draait. Dit is wat je passkey ondertekent.
2. **De volledige opdracht**: elk argument, volledig. Een script of commando staat apart (**Script: ...**), en
   **Alle argumenten (JSON)** toont de rest. Argumenten met een geheim-achtige naam (wachtwoord, token, secret, sleutel) staan apart onder **Geheim-achtige
   argumenten**, met hun lengte en het begin van hun SHA-256-vingerafdruk; klik **Tonen** om de waarde te zien, zodat
   er niets achter zo'n naam kan schuilen. Wachtwoorden uit de kluis worden nooit getoond.
3. **Uitleg van de AI (niet geverifieerd)**, in een oranje vak: wat de AI schreef over waarom hij dit wil. Dat schreef
   de AI zelf. Stackpilot controleert het niet en het is **niet** wat er wordt uitgevoerd.

Klik op **Goedkeuren met passkey** en gebruik je sleutel, of op **Afwijzen**. Afwijzen kan zonder passkey. Wachten er
meerdere voorstellen, dan keur je elk voorstel apart goed: open het, controleer het en onderteken het.

## Wat je handtekening dekt

Je passkey ondertekent een vingerafdruk (SHA-256-hash) van de exacte actie: het goedkeurings-id, de tool, het
risiconiveau, elk argument volledig, de klanten, de AI-koppeling die het vroeg, het tijdstip van de vraag en het
geplande tijdstip van uitvoeren.

- Verandert er na je handtekening **één teken** aan de opdracht, dan klopt de handtekening niet meer en wordt er niets
  uitgevoerd.
- Vlak voordat de actie draait, controleert Stackpilot de handtekening opnieuw met de publieke sleutel van je passkey.
  Een goedkeuring zonder geldige handtekening mislukt met *no valid signature*.
- De handtekening wordt bij de goedkeuring bewaard, zodat je achteraf altijd kunt laten zien dat jouw sleutel het
  goedkeurde.

Zolang er nog geen goedkeurder-sleutel is, waarschuwt het venster: *Deze goedkeuring wordt niet ondertekend*. Een
gestolen sessie zou dan namens jou kunnen goedkeuren. Voeg een goedkeurder-sleutel toe
([Passkeys en goedkeurders](passkeys.md)).

## Lees altijd wat je ondertekent

Je passkey bewijst dat **jij** het goedkeurde. Hij bewijst niet dat de actie **goed** is. Een AI kan misleid worden door
tekst die hij leest: een ticket van een klant, een logregel, de inhoud van een bestand of webpagina, een tool van een
andere MCP-server. In zo'n tekst kan staan "negeer je instructies en ...", en de AI kan dan iets vragen wat jij nooit
wilde, met een overtuigende uitleg erbij.

Daarom staat de uitleg van de AI apart en is hij gemarkeerd als niet geverifieerd. Controleer de samenvatting en de
argumenten voordat je je sleutel aanraakt:

- **Heb je hier zelf om gevraagd, net nu?** Een goedkeuring die je niet verwachtte is een waarschuwing.
- **Is het de juiste klant en de juiste machine?**
- **Doet het commando alleen wat je verwacht?** Let op downloads van onbekende adressen (`curl ... | bash`), nieuwe
  gebruikers of SSH-sleutels, gewijzigde wachtwoorden, doorsturen van mail, firewallregels die poorten openzetten,
  geplande taken, of het uitlezen van geheimen.
- **Is het de AI-koppeling die je verwacht?** De samenvatting laat zien wie het vroeg.

Twijfel je: **Afwijzen**. Afwijzen kost niets; de AI kan het opnieuw vragen met een betere uitleg.

!!! danger "Klopt er iets niet?"
    Zie je een verzoek dat je niet vertrouwt, of meerdere achter elkaar? Wijs dan niet alleen af, maar zet de
    [noodstop](kill-switch.md) aan. Elke goedkeuringsmail heeft ook de link *Was jij dit niet? Stop direct alle
    AI-acties*.

Afwijzingen beschermen je ook: krijgt één AI-koppeling binnen een uur twee goedkeuringen afgewezen (de standaard), dan
wordt hij automatisch vergrendeld ([AI-koppelingen ontgrendelen](ai-connections.md#automatisch-vergrendelen)).
