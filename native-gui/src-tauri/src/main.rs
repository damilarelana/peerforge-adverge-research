//! `pf-native` — print the shell plan the native window renders (PART 318 §318.6).
//!
//! Reads `native-gui/nav_contract.tsv` (generated from `gui/frontend/nav.js`),
//! refuses a contract with defects, and prints the plan as JSON on stdout. Exit
//! codes: 0 valid, 1 invalid or unreadable, 2 usage error.

use std::process::ExitCode;

use peerforge_native::Contract;

fn default_contract_path() -> String {
    format!("{}/../nav_contract.tsv", env!("CARGO_MANIFEST_DIR"))
}

fn main() -> ExitCode {
    let mut args = std::env::args().skip(1);
    let path = match args.next() {
        None => default_contract_path(),
        Some(value) if value == "--help" || value == "-h" => {
            println!("usage: pf-native [contract.tsv]");
            return ExitCode::SUCCESS;
        }
        Some(value) => value,
    };
    if args.next().is_some() {
        eprintln!("usage: pf-native [contract.tsv]");
        return ExitCode::from(2);
    }

    let text = match std::fs::read_to_string(&path) {
        Ok(text) => text,
        Err(error) => {
            eprintln!("cannot read {}: {}", path, error);
            return ExitCode::FAILURE;
        }
    };
    let contract = match Contract::parse(&text) {
        Ok(contract) => contract,
        Err(error) => {
            eprintln!("cannot parse {}: {}", path, error);
            return ExitCode::FAILURE;
        }
    };
    let problems = contract.validate();
    if !problems.is_empty() {
        for problem in &problems {
            eprintln!("contract defect: {}", problem);
        }
        return ExitCode::FAILURE;
    }
    print!("{}", contract.plan());
    ExitCode::SUCCESS
}
