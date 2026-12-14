# XML validator

`scenario-studio validate scenario.xosc road.xodr` or `scenario-studio mcp validator`. The MCP tool validate takes xosc and xodr as strings and returns actual validated versions. XML parser errors and XSD diagnostics reach the caller. The file header selects OpenSCENARIO 1.2 or 1.3. Roads use OpenDRIVE 1.7. XSD includes come from the pinned esmini source. The standalone profile expects Ego first, unique names, an existing road, inline vehicles, a finite storyboard trigger and a single road.xodr reference. Models, controllers and external catalogs are outside the profile. Simulation supplies the wall-clock termination bound.

For project-specific document rules, publish a callable under scenario_studio.xml_checks. It receives the validated scenario and road lxml roots. Raise ValueError with an actionable diagnostic to request repair.
