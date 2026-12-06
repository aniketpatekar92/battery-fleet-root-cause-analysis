"""ALL dollar and site assumptions for impact.py live here, and ONLY here.

Every value below is an ASSUMPTION chosen to be plausible and easy to replace.
None of them is a Tesla figure, a customer contract term or a market price quote.
Each one carries a  # FILL:  marker: replace it with a sourced number before quoting.
Results computed from these are ILLUSTRATIVE, scaled from lab 18650 cells.
"""

ASSUMPTIONS = {
    # --- fleet shape -------------------------------------------------------------
    "num_sites": dict(value=500, unit="sites",
        note="ASSUMPTION. Size of the fleet to scale to.  # FILL: real fleet count"),
    "site_energy_mwh": dict(value=100.0, unit="MWh",
        note="ASSUMPTION. Usable energy per site (e.g. a 25 MW / 4 h site).  # FILL: real site rating"),
    "site_power_mw": dict(value=25.0, unit="MW",
        note="ASSUMPTION. Site power rating.  # FILL"),
    "affected_site_fraction": dict(value=0.10, unit="fraction",
        note="ASSUMPTION. Share of sites operated like the worst cohort.  # FILL: from fleet duty-cycle data"),
    # --- usage --------------------------------------------------------------------
    "efc_per_year": dict(value=365.0, unit="EFC/yr",
        note="ASSUMPTION. ~1 equivalent full cycle per day (daily arbitrage).  # FILL"),
    "lab_to_field_fade_scale": dict(value=0.5, unit="x",
        note="ASSUMPTION. Field cells (LFP/NMC, managed SOC window, active thermal control) fade slower "
             "per EFC than these unmanaged lab 18650s cycled 4.2-3.2 V. 0.5 = half.  # FILL: from field data"),
    # --- value of energy ----------------------------------------------------------
    "value_usd_per_mwh": dict(value=60.0, unit="$/MWh", low=30.0, high=120.0,
        note="ASSUMPTION. Value of one MWh of lost dispatchable energy (arbitrage spread / capacity value).  # FILL"),
    # --- instrumentation-driven derates (from the temperature-sentinel finding) ---------------
    "sensor_fault_rate_per_site_year": dict(value=None, unit="events/site/yr",
        note="DERIVED from the lab data at run time: share of cells with a temperature-sentinel fault "
             "(a lab proxy, not a field failure rate).  # FILL: from field fault logs"),
    "derate_hours_per_sensor_event": dict(value=48.0, unit="h",
        note="ASSUMPTION. Time a site runs derated until a technician replaces the sensor.  # FILL: real MTTR"),
    "derate_fraction": dict(value=0.25, unit="fraction",
        note="ASSUMPTION. Share of site power held back while thermal protection is blind.  # FILL"),
    "dispatch_hours_per_day": dict(value=4.0, unit="h/day",
        note="ASSUMPTION. Hours per day the site actually dispatches (lost output only counts then).  # FILL"),
}
