# Theseus OAI-PMH API Reference (Verified)

## Verified Endpoint
- **Base URL:** `https://www.theseus.fi/server/oai/request`
- **Repository Name:** `Theseus` (DSpace OAI-PMH Data Provider)
- **Metropolia Set:** `com_11111_52070` (`Metropolia Ammattikorkeakoulu / Metropolia University of Applied Sciences`)
- **Chosen Metadata Format:** `xoai` (17 formats supported in total, including `oai_dc`, `kk`, `qdc_kk`, `mets`, `dim`)

## Why `xoai` Over `oai_dc`
`oai_dc` collapses keywords, degree programmes, disciplines, and specializations into flat `<dc:subject>` elements. `xoai` separates them into explicit sub-elements:
- `subject/yso` & `subject/other` -> keywords
- `subject/degreeprogram` -> degree programme
- `subject/discipline` & `subject/specialization` -> academic subject/specialization
- `description/abstract` -> abstract
- `date/issued` -> publication year
- `identifier/uri` -> canonical `https://www.theseus.fi/handle/...` URL

## Protocol Verbs Used
1. `Identify`: Verifies repository identity and base metadata.
2. `ListMetadataFormats`: Lists supported `metadataPrefix` values.
3. `ListSets`: Discovers repository communities/collections and `setSpec` IDs.
4. `ListRecords`: Paginated harvest (`100` records/page) supporting `set`, `metadataPrefix`, `from`, `until` (ISO date `YYYY-MM-DD`), and `resumptionToken`.
5. `GetRecord`: Fetches a single record by `identifier` (e.g. `oai:theseus.fi:11111/301063`) for spot verification.

## Note on Bare URL Behavior
Requesting `/server/oai/request` without `?verb=...` returns `<error code="badVerb">Illegal verb</error>`—this is standard OAI-PMH behavior confirming the endpoint is active.
