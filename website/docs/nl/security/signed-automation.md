# Ondertekende automatisering

Sommige dingen in Stackpilot draaien later, vanzelf, zonder dat iemand meekijkt: geplande taken, deployments, runbooks
en automatisch herstel. Als een AI die zou kunnen maken of wijzigen, kan hij een commando klaarzetten dat vannacht
draait. Daarom zijn deze **ondertekend**: een mens keurt de inhoud één keer goed met een passkey, en Stackpilot voert
het alleen uit zolang de inhoud precies is wat er ondertekend is.

## Wat ondertekend wordt

| Wat | De handtekening dekt |
| --- | --- |
| **Geplande taken** met een eigen commando | Het soort taak, de doelen, het commando (Linux en Windows) en waar het draait |
| **Deployments** | Repository, node, container, pad, branches, setup- en deploy-commando's, service en *automatisch deployen* |
| **Runbooks** | Alle stappen, zoals ze geschreven zijn. Een beschermde stap die bij de start een waarde krijgt (`{{params.x}}`, de klant, het resultaat van een eerdere stap) vraagt toch elke keer om goedkeuring: die waarden zijn nooit ondertekend |
| **Regels voor automatisch herstel** | Trigger, voorwaarden, het runbook, de parameters en de klant |

Geplande taken van de ingebouwde soorten (updates, back-ups, controles) hebben geen eigen commando en hoeven niet
ondertekend te worden.

## Hoe het ondertekend wordt

- **In de app**: sla je een van deze op, dan vraagt Stackpilot **Bevestig met je passkey**. Met een
  **goedkeurder**-passkey onderteken je het daarmee op jouw naam. Met een andere passkey (bijvoorbeeld een
  gesynchroniseerde telefoon-passkey die geen goedkeurder is) wordt de wijziging wel opgeslagen, maar blijft hij
  **Niet ondertekend — een goedkeurder moet opslaan**: hij draait niet zelfstandig tot een beheerder hem opslaat met
  een goedkeurder-passkey. Zolang er nog geen goedkeurder-sleutel is, ondertekent elke keer opslaan.
- **Via de AI**: `save_scheduled_task`, `save_deployment`, `save_runbook` en `save_remediation_rule` zijn
  [beschermde acties](index.md#wat-beschermd-is-de-bodem). Keur je er een goed met je passkey, dan wordt de opgeslagen
  inhoud na het uitvoeren ondertekend.

## Na een wijziging: opnieuw ondertekenen

Elke wijziging aan de inhoud maakt de handtekening ongeldig. Dan:

- draait een geplande taak of deployment **niet**. De run wordt als mislukt gemarkeerd met *changed since it was
  signed; sign it again*;
- hebben `run_deployment` en `run_scheduled_task` door de AI elke keer een ondertekende goedkeuring nodig;
- heeft elke beschermde stap van een runbook een eigen goedkeuring nodig, ook als automatisch herstel het runbook
  start.

Opnieuw ondertekenen: open het item, controleer wat het doet en sla het op. Bevestig met een goedkeurder-passkey.

## Nu uitvoeren

Een van deze met de hand starten voert meteen code uit, dus daarvoor is ook een verse bevestiging met een
**goedkeurder**-passkey nodig: **Nu uitvoeren** van een geplande taak met een eigen commando of Proxmox-onderhoud, een
deployment uitvoeren en een runbook starten. Geplande taken van de ingebouwde soorten starten zonder.

!!! info "Deployments en GitHub"
    De handtekening dekt de instellingen en commando's van de deployment, niet de code in de repository. Staat
    *automatisch deployen* aan, dan zet een push naar de branch nog steeds de nieuwe code neer. Beveilig je
    GitHub-account goed (tweestapsverificatie, passkey) en zet automatisch deployen alleen aan voor repositories die je
    vertrouwt.

## Na de update: controleer wat er al was

Geplande taken, deployments, runbooks en herstelregels die er al waren vóór de update, zijn automatisch als ondertekend
gemarkeerd (ondertekend door *migration*), zodat er niets stopte. Maar niemand heeft er met deze bril naar gekeken.
Loop ze één keer na:

1. **Automatisering → Geplande taken**: elke taak met een eigen commando.
2. **Automatisering → Software & uitrol → Deployments**: elke deployment, vooral de deploy- en setup-commando's.
3. **Automatisering → Runbooks**: de stappen van elk runbook.
4. **Automatisering → Automatisch herstel**: elke regel.

Herken je iets niet, of doet een commando meer dan je verwacht? Verwijder het. Klopt het? Sla het één keer op en
bevestig met je goedkeurder-passkey, zodat het op jouw naam ondertekend is.
