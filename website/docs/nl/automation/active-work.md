# Lopende taken

**Vandaag → Lopende taken** toont in één lijst alles wat loopt, wacht of gepland staat, per klant. Elke regel heet
**[Klant] - Taak**, met een status, de voortgang waar die bekend is en een link naar de pagina waar het werk loopt.

## Wat je ziet

Stackpilot verzamelt dit zelf:

- geplande taken (hun volgende run in de komende 7 dagen) en taakuitvoeringen
- runbook-runs, met de stap waar ze zijn en of ze wachten op goedkeuring of invoer
- dataoverdrachten tussen machines (Servers → Data kopiëren, of `copy_data` via de AI)
- agent-jobs zoals pakketupdates of agent-updates
- uitrol, AI-goedkeuringen die op een beheerder wachten, wijzigingen uit de wijzigingskalender, automatisch
  herstel, de nachtelijke checks en de eigen backups van de app

Afgerond en mislukt werk blijft 24 uur zichtbaar.

## Statussen

| Status | Betekenis |
| --- | --- |
| Bezig | Loopt nu |
| Wacht | Wacht op iemand: een goedkeuring, invoer, een gepland tijdstip of een persoon |
| Geblokkeerd | Kan pas verder als er iets is opgelost |
| Gepland | Start later (volgende run, geplande wijziging) |
| Mislukt / Klaar | Afgerond in de afgelopen 24 uur |

Filter op *Open*, *Bezig*, *Wacht*, *Gepland*, *Problemen* of *Alles*, op soort werk, en groepeer per klant. De
klantkiezer bovenin beperkt de pagina tot één klant. Het getal in het menu telt wat bezig is en wat op iemand wacht.

## Werkitems

Sommig werk loopt dagen en buiten Stackpilot om, zoals schijven in stappen vervangen of een mailmigratie. Voeg het
toe met **Nieuw werkitem**: klant, titel, soort, status, voortgang (of stappen die hem tellen), volgende stap,
waar het op wacht en een streefdatum. Elke statuswijziging en logregel wordt bewaard met naam en tijd.

## Via de AI

- `list_active_work`: hetzelfde overzicht, te filteren op klant, status of soort.
- `save_work_item` (scope **work**): een werkitem maken of bijwerken, bijv. "zet de Plex-migratie op wacht, we
  wachten op de schijf".
