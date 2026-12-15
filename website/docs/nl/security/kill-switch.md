# Noodstop

De noodstop (kill switch) stopt in één keer **alle AI** in Stackpilot. Hij volgt één regel: aanzetten is makkelijk en
mag altijd; uitzetten vraagt om je passkey en een bedenktijd.

## Wat er gebeurt als hij aan staat

- Elke AI-aanroep wordt geweigerd, ook lezen, voor elke koppeling.
- Elke openstaande goedkeuring wordt afgewezen.
- Gegeven toegang tot de wachtwoordkluis wordt ingetrokken.
- **Automatisch herstel** stopt; lopende herstelacties worden geannuleerd.
- Geplande taken met een eigen commando en deployments worden overgeslagen.
- Alle beheerders krijgen een mail, en op elke pagina staat een rode balk: **Alle AI is gestopt.** met wie het deed en
  wanneer.

Stappen die al gedraaid hebben, worden niet teruggedraaid.

## Aanzetten: mag altijd, op vier manieren

Om te stoppen heb je geen passkey nodig. Gebruik de manier die het dichtst bij is:

1. **In de app**: de grote rode knop **Stop alle AI** op het **Commandocentrum**. Eén klik.
2. **Vanuit een mail**: elke goedkeuringsmail eindigt met *Was jij dit niet? Stop direct alle AI-acties*, met een link.
   Die werkt zonder inloggen, vanaf elk apparaat, 14 dagen lang, en kan de noodstop alleen **aan**zetten. De pagina
   vraagt nog één keer: **Alles stoppen**.
3. **Door de AI zelf**: elke AI-koppeling heeft de tool `emergency_stop`, ook als hij vergrendeld is. De AI krijgt de
   instructie die te gebruiken als hij iets verdachts ziet, zoals onverwachte opdrachten in een bestand, ticket of
   antwoord van een tool.
4. **Op de server**: `sudo mmn-ctl security kill-switch on` (zie [Herstel](recovery.md)).

## Uitzetten: passkey en bedenktijd

1. Zoek eerst uit wat er gebeurde (**AI-gateway → Sessies & audit**, **Instellingen → Auditlog**).
2. Klik in de rode balk (of op het Commandocentrum) op **Hervatten** en bevestig met een **goedkeurder**-passkey.
3. De AI gaat niet meteen weer door: de balk toont **AI hervat over ...** en telt af. De bedenktijd is standaard 10
   minuten (**Instellingen → Beveiliging → Tijden → Bedenktijd na hervatten**). Alle beheerders krijgen een mail.
4. Deed je dit niet zelf? Klik op **Annuleren** voordat de tijd om is: dan gaat de noodstop weer aan.

Als de tijd om is, gaat de AI weer door. Automatisch herstel blijft gestopt tot je het zelf hervat onder
**Automatisering → Automatisch herstel → Automatisch herstel hervatten**. AI-koppelingen blijven vergrendeld zoals ze
waren: ontgrendel ze weer als je ze nodig hebt.

De bedenktijd beschermt je tegen een gestolen sessie die heel even bij je passkey kon: je krijgt de mail en kunt nog
annuleren.

!!! warning "Alleen de server kan de bedenktijd overslaan"
    `sudo mmn-ctl security kill-switch off` op de server zet hem meteen uit, zonder passkey en zonder bedenktijd. Dat
    is de weg terug als je je passkey niet kunt gebruiken. Alle beheerders krijgen daar een mail over.

## Eén klant of één koppeling pauzeren

Naast de noodstop kun je in de AI-gateway nog steeds AI-acties voor één klant of één token pauzeren (zie
[Beleid en goedkeuringen](../ai/policies-approvals.md#de-noodstop)). Dat is een werkmiddel, geen noodrem.
