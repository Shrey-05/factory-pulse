"""FactoryPulse - manufacturing operations planning and production readiness.

A small, dependency-free engine that turns demand, component supply, partner
capacity, quality and shipment data into a committed production plan and the
exception list that goes with it.

    from factorypulse import dataio, report
    ctx = dataio.load_context()
    bundle = report.build_bundle(ctx)
    report.write_all(ctx, bundle)
"""

__version__ = "1.0.0"

from . import (capacity, config, dataio, delivery, input_plan, npi, oem,
               planning, quality, report, supply_chain)

__all__ = ["capacity", "config", "dataio", "delivery", "input_plan", "npi",
           "oem", "planning", "quality", "report", "supply_chain"]
