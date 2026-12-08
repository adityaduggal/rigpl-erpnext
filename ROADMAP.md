# Roadmap: shop-floor machine integration

Epic: #304.

## Goal

Record the quantity and the employee from the machines on the Process Job Card RIGPL (Job Card).
Control the station computers from ERPNext. Add machine types in phases.

Label printing is first, because it is the least complex.

## Workstation architecture

| Record | Meaning | Content |
|---|---|---|
| Station Computer (new) | 1 computer | ERPNext user, allowed IP, Windows edition, program version |
| Workstation (exists) | 1 physical machine | Station Computer, Asset, Machine Type, Machine Interface, automation level, allowed operations, own capability rules |
| Machine Type RIGPL (new, tree) | Kind of machine | Capability rules that child types and machines inherit |

- A computer is not a Workstation. 1 computer can serve more than 1 machine.
- Example tree: Marking > Laser. Marking > Label Printer > Colour, Thermal. Grinding > Surface > Vertical Spindle Rotary.
- The maker and model come from the Asset.

### Capability rules

- A rule has an operation, Allow or Deny, item attribute conditions and a necessary fixture.
- A rule on the Workstation overrides the rule on the type. At the same level, Deny wins. No rule means allowed.
- Example: 1 vertical spindle grinder cannot grind HSS parting tools. A different one can, with a jig.

### Automation levels

| Level | Quantity comes from |
|---|---|
| L0 | Manual Job Card |
| L1 | Barcode scan and typed quantity |
| L2 | Sensor or counter |
| L3 | Machine controller or SDK |

A machine goes up 1 level only when the level below works.

## Phase 1: label printing

| Issue | Work |
|---|---|
| #283 | Machine, computer and label facts |
| #284 | Machine Type tree, Station Computer, capability rules |
| #285 | Label printing operations and Machine Interface values |
| #286 | Spike: print offline to both printer types |
| #287 | Shared label text builder |
| #288 | Label layouts in ERPNext |
| #289 | Station user, role and secrets |
| #290 | Station API |
| #291 | Print log and quantity on the draft Job Card |
| #292 | Station program with offline queue |
| #293 | Pilot and sign-off |
| #294 | Pack size on Item, after 200 Job Card linked prints or 8 weeks |

The machine and computer details for #283 are in a ToDo on the development site, not on GitHub.

Order: #283 and #286 first. Then #284, #287 and #289. Then #285, #288, #290, #291 and #292. Then #293.

Exit: 2 weeks with no Excel export for labels, correct Job Card quantities, and a successful network cable pull test.

## Later phases

| Phase | Issue | Content |
|---|---|---|
| 2 | #295 | Laser marking pilot through the EZCAD2 SDK. Needs #161. |
| 3 | #296 | Offline work for production |
| 4 | #297 | Fingerprint at the station |
| 5 | #298 | Station computer control from ERPNext |
| 6 | #299 | All laser marking machines |
| 7 | #300 | Biometric attendance to Employee Checkin |
| 8 | #301 | Packing, grinders, cutting, CNC, heat treatment |
| 9 | #302 | Barcode, consumables, carbide scrap, less paper |

All phases: #303 (secret scan) and adityaduggal/rohit-common#47 (Bouncify API key).

## Design rules

- A station only inserts log rows. The server changes Job Cards.
- Each event has a station UUID, so a re-send does nothing.
- A station accepts a fixed list of actions from ERPNext, and never a shell command.
- Each station holds some hours of work. ERPNext flags a station that has less.

## Decisions

| Subject | Decision |
|---|---|
| Station software | 1 program on each computer. No factory server now. A factory server can come later. |
| Laser count | Our program drives the laser through the SDK and counts the marks. |
| Outage | A station holds queued work, because ERPNext is hosted off site. |
| Employee identity | Phase 1: scan or pick the ID. Later: USB fingerprint reader. |
| Lockdown | Built-in Windows features. No security software of our own. |

## Windows administrator accounts (phase 5)

- No generic or shared administrator account. Disable the built-in Administrator.
- Each approved System Manager has a named Windows administrator account with its own password.
- These accounts are disabled until ERPNext gives a grant with an expiry. A local emergency account stays, with its password in safe custody.
- Each computer has its own random administrator password. ERPNext keeps it encrypted, in production only.
- Only an approved System Manager can read a password. ERPNext records who read it, when and why.
- After a password is read or shared, for example for local debugging, ERPNext changes it at a set later time. It also changes each password on a schedule.
- ERPNext keeps the old password until the station confirms the new one. An offline station changes it when it connects.
- The station sends sign-ins and administrator actions to ERPNext.
- Use BitLocker, a BIOS password and no USB boot.
- Limit: a Windows administrator can always get to a file on that computer. These controls show who did it, and make the access short. They do not make it impossible.

## Public or private

This repository is public. Secrets stay in Windows Credential Manager.
Never commit or post these items:

- keys and passwords
- computer inventory, IPs, serial numbers and remote tool IDs
- firewall files
- vendor DLLs
- label design files
- employee and fingerprint data
