//! PeerForge Adverge native parity core (PART 318 §318.6).
//!
//! The native shell must render the same information architecture as the web
//! shell: five destinations, the same rail partition, the same panel-to-
//! destination mapping. The single source of that architecture is
//! `gui/frontend/nav.js`; `scripts/gui/export_nav_contract.py` exports it to
//! `native-gui/nav_contract.tsv`, and this crate parses and validates that file.
//!
//! No dependencies, deliberately. A parity core that needs a package registry
//! cannot be verified on a host without network access, and a parity claim that
//! cannot be verified is not a claim.
//!
//! Validation rules, all of which are errors rather than warnings:
//!
//! 1. exactly five destinations, unique ids;
//! 2. every destination has at least one rail entry;
//! 3. every rail entry names a panel the contract also maps;
//! 4. the rail entry's destination agrees with the panel's own destination;
//! 5. no destination lists the same panel twice.

use std::collections::{HashMap, HashSet};

pub const EXPECTED_DESTINATIONS: usize = 5;

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Destination {
    pub id: String,
    pub label: String,
    pub path: String,
    pub icon: String,
}

#[derive(Debug, Clone, Default, PartialEq, Eq)]
pub struct Contract {
    pub destinations: Vec<Destination>,
    pub rail: Vec<(String, String)>,
    pub panel: Vec<(String, String)>,
    /// (panel, other, "in"|"out") — the integration graph (PART 358 §358.22).
    pub feed: Vec<(String, String, String)>,
    /// (panel, mode, parent) — the placement taxonomy (PART 358 §358.22).
    pub place: Vec<(String, String, String)>,
}

impl Contract {
    /// Parse the tab-separated contract. `#` lines are comments and are skipped.
    pub fn parse(text: &str) -> Result<Contract, String> {
        let mut contract = Contract::default();
        for (number, raw) in text.lines().enumerate() {
            let line = raw.trim_end_matches('\r');
            if line.trim().is_empty() || line.starts_with('#') {
                continue;
            }
            let fields: Vec<&str> = line.split('\t').collect();
            match fields.as_slice() {
                ["dest", id, label, path, icon] => contract.destinations.push(Destination {
                    id: (*id).to_string(),
                    label: (*label).to_string(),
                    path: (*path).to_string(),
                    icon: (*icon).to_string(),
                }),
                ["rail", destination, panel] => contract
                    .rail
                    .push(((*destination).to_string(), (*panel).to_string())),
                ["panel", panel, destination] => contract
                    .panel
                    .push(((*panel).to_string(), (*destination).to_string())),
                ["feed", panel, other, direction] => {
                    if *direction != "in" && *direction != "out" {
                        return Err(format!(
                            "line {}: feed direction must be in or out, found {}",
                            number + 1,
                            direction
                        ));
                    }
                    contract.feed.push((
                        (*panel).to_string(),
                        (*other).to_string(),
                        (*direction).to_string(),
                    ))
                }
                ["place", panel, mode, parent] => {
                    if !matches!(*mode, "standalone" | "nested" | "grouped") {
                        return Err(format!(
                            "line {}: placement mode {} is not standalone, nested or grouped",
                            number + 1,
                            mode
                        ));
                    }
                    contract.place.push((
                        (*panel).to_string(),
                        (*mode).to_string(),
                        (*parent).to_string(),
                    ))
                }
                _ => {
                    return Err(format!(
                        "line {}: unrecognised contract record with {} field(s)",
                        number + 1,
                        fields.len()
                    ))
                }
            }
        }
        Ok(contract)
    }

    pub fn destination(&self, id: &str) -> Option<&Destination> {
        self.destinations.iter().find(|row| row.id == id)
    }

    pub fn panel_owner(&self, panel: &str) -> Option<&str> {
        self.panel
            .iter()
            .find(|(name, _)| name == panel)
            .map(|(_, owner)| owner.as_str())
    }

    pub fn rail_for(&self, destination: &str) -> Vec<String> {
        self.rail
            .iter()
            .filter(|(owner, _)| owner == destination)
            .map(|(_, panel)| panel.clone())
            .collect()
    }

    /// Every defect, not the first one: a builder fixing a contract wants the list.
    pub fn validate(&self) -> Vec<String> {
        let mut problems = Vec::new();
        if self.destinations.len() != EXPECTED_DESTINATIONS {
            problems.push(format!(
                "expected {} destinations, found {}",
                EXPECTED_DESTINATIONS,
                self.destinations.len()
            ));
        }
        let mut seen: HashSet<&str> = HashSet::new();
        for destination in &self.destinations {
            if !seen.insert(destination.id.as_str()) {
                problems.push(format!("duplicate destination id {}", destination.id));
            }
            if destination.path.is_empty() || !destination.path.starts_with('/') {
                problems.push(format!(
                    "destination {} has a path that is not absolute",
                    destination.id
                ));
            }
            if self.rail_for(&destination.id).is_empty() {
                problems.push(format!("destination {} has no rail entries", destination.id));
            }
        }
        let mut per_destination: HashMap<&str, HashSet<&str>> = HashMap::new();
        for (destination, panel) in &self.rail {
            if self.destination(destination).is_none() {
                problems.push(format!(
                    "rail entry names unknown destination {}",
                    destination
                ));
                continue;
            }
            match self.panel_owner(panel) {
                None => problems.push(format!(
                    "rail panel {} has no panel record",
                    panel
                )),
                Some(owner) if owner != destination => problems.push(format!(
                    "rail panel {} is listed under {} but owned by {}",
                    panel, destination, owner
                )),
                Some(_) => {}
            }
            let bucket = per_destination.entry(destination.as_str()).or_default();
            if !bucket.insert(panel.as_str()) {
                problems.push(format!(
                    "rail duplicate: {} listed twice under {}",
                    panel, destination
                ));
            }
        }
        for (panel, owner) in &self.panel {
            if self.destination(owner).is_none() {
                problems.push(format!(
                    "panel {} is mapped to unknown destination {}",
                    panel, owner
                ));
            }
        }
        for (panel, other, direction) in &self.feed {
            if self.panel_owner(panel).is_none() {
                problems.push(format!("feed names unmapped panel {}", panel));
            }
            if self.panel_owner(other).is_none() {
                problems.push(format!("feed names unmapped panel {}", other));
            }
            if direction != "in" && direction != "out" {
                problems.push(format!("feed direction {} is not in or out", direction));
            }
        }
        for (panel, mode, parent) in &self.place {
            if self.panel_owner(panel).is_none() {
                problems.push(format!("place names unmapped panel {}", panel));
            }
            if !matches!(mode.as_str(), "standalone" | "nested" | "grouped") {
                problems.push(format!("placement mode {} is not a mode", mode));
            }
            if mode == "nested" {
                if parent.is_empty() {
                    problems.push(format!("nested panel {} has no parent", panel));
                } else if self.panel_owner(parent).is_none() {
                    problems.push(format!("nested panel {} names unknown parent {}", panel, parent));
                }
            } else if !parent.is_empty() {
                problems.push(format!("{} panel {} carries a parent", mode, panel));
            }
        }
        problems
    }

    /// The shell plan as JSON. Hand-built because a JSON dependency would defeat
    /// the offline build; every value here is an id, label or path from the
    /// contract, and escaping covers the four characters JSON requires.
    pub fn plan(&self) -> String {
        let mut rows: Vec<String> = Vec::with_capacity(self.destinations.len());
        for destination in &self.destinations {
            rows.push(format!(
                "    {{\"id\": \"{}\", \"label\": \"{}\", \"path\": \"{}\", \"icon\": \"{}\", \"rail\": {}}}",
                escape(&destination.id),
                escape(&destination.label),
                escape(&destination.path),
                escape(&destination.icon),
                self.rail_count_json(&destination.id)
            ));
        }
        let mut out = String::from("{\n  \"destinations\": [\n");
        out.push_str(&rows.join(",\n"));
        out.push_str(&format!(
            "\n  ],\n  \"panels\": {},\n  \"rail_entries\": {},\n  \"feeds\": {},\n  \"placements\": {},\n  \"valid\": {}\n}}\n",
            self.panel.len(),
            self.rail.len(),
            self.feed.len(),
            self.place.len(),
            if self.validate().is_empty() { "true" } else { "false" }
        ));
        out
    }

    fn rail_count_json(&self, destination: &str) -> String {
        let mut out = String::from("[");
        for (index, panel) in self.rail_for(destination).iter().enumerate() {
            if index > 0 {
                out.push_str(", ");
            }
            out.push_str(&format!("\"{}\"", escape(panel)));
        }
        out.push(']');
        out
    }
}

fn escape(value: &str) -> String {
    let mut out = String::with_capacity(value.len());
    for character in value.chars() {
        match character {
            '"' => out.push_str("\\\""),
            '\\' => out.push_str("\\\\"),
            '\n' => out.push_str("\\n"),
            '\r' => out.push_str("\\r"),
            '\t' => out.push_str("\\t"),
            other => out.push(other),
        }
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;

    const CONTRACT: &str = include_str!("../../nav_contract.tsv");

    #[test]
    fn contract_parses_and_validates() {
        let contract = Contract::parse(CONTRACT).expect("contract must parse");
        let problems = contract.validate();
        assert!(problems.is_empty(), "contract defects: {:?}", problems);
    }

    #[test]
    fn five_destinations_in_order() {
        let contract = Contract::parse(CONTRACT).unwrap();
        let ids: Vec<&str> = contract
            .destinations
            .iter()
            .map(|row| row.id.as_str())
            .collect();
        assert_eq!(ids, ["research", "runs", "library", "observatory", "settings"]);
    }

    #[test]
    fn every_destination_has_a_rail() {
        let contract = Contract::parse(CONTRACT).unwrap();
        for destination in &contract.destinations {
            assert!(
                !contract.rail_for(&destination.id).is_empty(),
                "{} has no rail",
                destination.id
            );
        }
    }

    #[test]
    fn a_broken_rail_is_reported_not_ignored() {
        let text = "# test\n\
                    dest\tresearch\tResearch\t/research\tR\n\
                    dest\truns\tRuns\t/runs\t>\n\
                    dest\tlibrary\tLibrary\t/library\tL\n\
                    dest\tobservatory\tObservatory\t/observatory\tO\n\
                    dest\tsettings\tSettings\t/settings\tS\n\
                    panel\tresearch\tresearch\n\
                    panel\tsources\tresearch\n\
                    rail\tresearch\tsources\n\
                    rail\truns\tsources\n";
        let contract = Contract::parse(text).expect("parse");
        let problems = contract.validate();
        assert!(
            problems.iter().any(|line| line.contains("owned by")),
            "ownership mismatch not reported: {:?}",
            problems
        );
        assert!(
            problems.iter().any(|line| line.contains("no rail entries")),
            "empty rail not reported: {:?}",
            problems
        );
    }

    #[test]
    fn plan_is_json_shaped_and_counts_agree() {
        let contract = Contract::parse(CONTRACT).unwrap();
        let plan = contract.plan();
        assert!(plan.starts_with('{'));
        assert!(plan.contains("\"panels\":"));
        assert!(plan.contains("\"valid\": true"));
        assert_eq!(
            contract.rail.len(),
            contract
                .destinations
                .iter()
                .map(|row| contract.rail_for(&row.id).len())
                .sum::<usize>()
        );
    }
}
