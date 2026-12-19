//! IZUMI BOOK Rust core library.
//!
//! PR-1 scope: locked design tokens ([`design`]) and the OOXML QC gate ([`qc`]).
//! PR-2 scope: the series profile ([`series`]), the canonical lesson contract and its
//! ecosystem exporters ([`contract`]), the bake pass with permanent stable IDs ([`bake`]),
//! publication rules ([`publication`]) and the release gate ([`preflight`]).
//! PR-3 scope: the semantic Layout IR compiler and its schemars-generated schema
//! ([`layout_ir`]).
#![forbid(unsafe_code)]

pub mod bake;
pub mod contract;
pub mod design;
pub mod layout_ir;
pub mod preflight;
pub mod publication;
pub mod qc;
pub mod series;
