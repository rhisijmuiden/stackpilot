# Passkeys en goedkeurders

Een **passkey** is een sleutelpaar dat op een apparaat staat dat jij in handen hebt: een beveiligingssleutel zoals een
YubiKey, je telefoon of je computer. Om hem te gebruiken raak je de sleutel aan of geef je je vingerafdruk, gezicht of
pincode. Een passkey werkt alleen op het eigen adres van Stackpilot, dus hij kan niet worden afgevist, geraden of uit
je AI-account worden gekopieerd.

Stackpilot gebruikt passkeys voor drie dingen:

- **inloggen** (in plaats van, of na, je wachtwoord);
- **beschermde wijzigingen bevestigen** in de app (het venster *Bevestig met je passkey*);
- **goedkeuringen ondertekenen** van AI-acties. Dat kan alleen met een **goedkeurder**-passkey.

## Je eerste passkey

Na de update naar de versie met passkeys logt elke beheerder één keer opnieuw in. Een beheerder zonder passkey ziet dan
de volledige pagina **Beveilig je account** en kan niets anders doen tot dat klaar is. Het gaat in drie stappen:

1. **Passkey**: geef de sleutel een naam die je later herkent (bijvoorbeeld *YubiKey sleutelbos*), vul eenmalig je
   wachtwoord in en vink **Ook als goedkeurder gebruiken** aan. Klik op **Passkey maken** en volg je browser: die vraagt
   welk apparaat je wilt gebruiken (deze computer, je telefoon of een beveiligingssleutel).
2. **Herstelcodes**: Stackpilot toont 10 herstelcodes, **maar één keer**. Klik op **Downloaden (.txt)** of
   **Printen**, bewaar ze op een veilige plek (niet op deze computer) en vink **Ik heb deze codes veilig bewaard** aan.
3. **Klaar**: klik op **Stackpilot openen**.

De allereerste goedkeurder-sleutel van de hele app zet de strenge beveiliging aan (zie het
[overzicht](index.md#wanneer-gaat-het-in)).

!!! warning "Passkeys hebben het juiste adres nodig"
    Passkeys werken alleen op het adres waarvoor Stackpilot is ingesteld (**Instellingen → Algemeen**, publiek adres,
    en **Instellingen → Webserver & proxy**). Open Stackpilot op dat adres, niet op een IP-adres, als je een passkey
    toevoegt of gebruikt. Het publieke adres wijzigen vraagt een goedkeurder-passkey, en zodra er een
    goedkeurder-sleutel is mag het niet leeg zijn.

## Goedkeurder-sleutels

Met een **goedkeurder**-sleutel kun je meer dan inloggen. Je:

- ondertekent goedkeuringen van AI-acties;
- ontgrendelt AI-koppelingen;
- hervat de AI na de noodstop;
- voegt een extra goedkeurder-sleutel toe;
- wijzigt **Instellingen → Beveiliging** en de optie *lezen als vergrendeld* van een koppeling;
- ondertekent geplande taken, deployments, runbooks en herstelregels (zie [Ondertekende automatisering](signed-automation.md));
- wijzigt de AI-vangrails, maakt gebruikers en API-tokens aan en wijzigt het publieke adres;
- doet wat code kan uitvoeren of machines en gegevens kan overschrijven: een console of node-shell openen, een
  opdracht op een machine uitvoeren, een VM of container vernietigen, een snapshot terugzetten, een back-up
  terugzetten (gasten, bestanden, back-updoelen, netwerkconfiguratie), gegevens tussen machines kopiëren, nu
  uitvoeren (taken met een commando, deployments, runbooks), een communityscript installeren, en op een werkplek
  afmelden of groepsbeleid vernieuwen.

Je andere passkeys blijven werken om in te loggen en voor de overige beschermde wijzigingen.

Je eerste sleutel wordt goedkeurder als je **Ook als goedkeurder gebruiken** aanvinkt. Een latere sleutel wordt alleen
goedkeurder als je dat bevestigt met een goedkeurder-sleutel die je al hebt. Stackpilot laat je nooit de laatste
goedkeurder-sleutel verwijderen.

## Advies: twee YubiKeys

We raden twee hardwarematige beveiligingssleutels (bijvoorbeeld YubiKeys) als goedkeurder aan:

- **één voor elke dag**, aan je sleutelbos;
- **één als reserve**, op een veilige plek (een kluis of een afgesloten la op een ander adres).

Registreer ze allebei onder **Mijn account → Passkeys → Passkey toevoegen**, elk met **Ook als goedkeurder gebruiken**
aangevinkt. Zet daarna onder **Instellingen → Beveiliging** de schakelaar **Alleen hardwaresleutels als goedkeurder**
aan.

Die schakelaar weigert *gesynchroniseerde* passkeys (iCloud-sleutelhanger, Google Wachtwoordmanager,
wachtwoordbeheerders) voor goedkeuringen. Gesynchroniseerde passkeys zijn handig, maar ze worden naar de cloud
gekopieerd: wie dat cloudaccount overneemt, heeft ook je passkey. Een hardwaresleutel kun je niet kopiëren.
Gesynchroniseerde passkeys werken nog wel om in te loggen.

Stackpilot laat je de schakelaar niet aanzetten zolang al je goedkeurder-sleutels gesynchroniseerd zijn, want dan kan
niemand nog iets goedkeuren. In de lijst met passkeys heeft elke sleutel het label **Hardware** of
**Gesynchroniseerd**, en goedkeurders hebben het label **Goedkeurder**.

Een passkey op je telefoon is prima om mee te beginnen. Stap over op twee hardwaresleutels zodra het kan.

## Je passkeys beheren

Onder **Mijn account → Passkeys** zie je elke passkey met zijn naam, labels, wanneer hij is toegevoegd en wanneer hij
voor het laatst is gebruikt.

- **Passkey toevoegen**: vraagt je te bevestigen met een passkey die je al hebt.
- **Verwijderen**: vraagt ook om je passkey. Met de verwijderde sleutel kun je daarna niet meer inloggen.

Alle beheerders krijgen een mail als er een passkey wordt toegevoegd of verwijderd, ook bij iemands allereerste
passkey (en de mail zegt het als de nieuwe sleutel goedkeurder is). Was jij het niet? Zet de
[noodstop](kill-switch.md) aan.

## Herstelcodes

Herstelcodes zijn voor als je je passkeys kwijtraakt. Je krijgt er 10; elke code werkt één keer.

Onder **Mijn account → Passkeys → Herstelcodes** zie je hoeveel er nog over zijn (*Bijna op* als het er weinig zijn).
**Nieuwe codes maken** geeft je 10 nieuwe nadat je met je passkey hebt bevestigd; de oude werken meteen niet meer.
Bewaar ze zoals een reservehuissleutel: in je wachtwoordbeheerder of op papier op een veilige plek. Stackpilot bewaart
alleen een vingerafdruk en kan ze niet nog eens tonen.

Hoe je ermee inlogt, lees je in [Herstel als je buitengesloten bent](recovery.md).

## Inloggen met een passkey

Op de inlogpagina heb je twee manieren:

- Klik op **Inloggen met passkey** en gebruik je sleutel. Een wachtwoord is niet nodig.
- Of vul je gebruikersnaam en wachtwoord in. Heb je een passkey, dan zie je daarna **Nog één stap**: klik op
  **Bevestigen met passkey**.

Een sessie van een beheerder duurt hooguit 24 uur en *Ingelogd blijven* geldt niet voor beheerders: je logt minstens
één keer per dag in met je sleutel. Inloggen met een goedkeurder-passkey telt meteen als de [ene passkey](ai-connections.md#een-passkey-in-de-app)
voor de beschermde acties van die inlog.

## Een beschermde wijziging bevestigen

Wijzig je in de app iets dat beschermd is, dan toont Stackpilot **Bevestig met je passkey** met wat je gaat bevestigen.
Klik op **Toon de gegevens die je ondertekent** om de precieze gegevens te zien, en daarna op **Bevestigen met
passkey**. Je bevestiging geldt alleen voor deze ene actie met precies deze gegevens, en vervalt na twee minuten.
Annuleer je, dan wordt er niets gewijzigd.
