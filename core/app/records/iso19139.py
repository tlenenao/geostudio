# SPDX-License-Identifier: Apache-2.0
"""Fiches ISO 19115/19139 (gmd) d'une collection (AUD-047, D11 : export ISO, pas de CSW) et d'un
item du catalogue (I07). Profil INSPIRE : identifiant, langue, jeu de caractères, norme de
métadonnées, contact, date, SRS, citation (édition), résumé, statut, maintenance, vignette,
mots-clés (libres + thème GEMET-INSPIRE), contraintes, catégorie, emprise spatiale et temporelle,
distribution, généalogie. Les deux fiches sont validées par XSD (scripts/standards_validate.py).
Toutes les valeurs passent par escape/quoteattr."""

from xml.sax.saxutils import escape, quoteattr

from app.catalog.metadata import ISO639_2B, resolve_inspire_theme, resolve_license

_NS = (
    'xmlns:gmd="http://www.isotc211.org/2005/gmd" '
    'xmlns:gco="http://www.isotc211.org/2005/gco" '
    'xmlns:gml="http://www.opengis.net/gml/3.2" '
    'xmlns:xlink="http://www.w3.org/1999/xlink"'
)
_CODELIST = "http://standards.iso.org/iso/19139/resources/gmxCodelists.xml"
# Fréquences du catalogue curé (app.catalog.metadata.FREQUENCIES) -> MD_MaintenanceFrequencyCode.
_MAINTENANCE = {
    "continuous": "continual",
    "daily": "daily",
    "weekly": "weekly",
    "monthly": "monthly",
    "quarterly": "quarterly",
    "annual": "annually",
    "irregular": "irregular",
}
# contentStatus d'item -> MD_ProgressCode ("none" : pas de statut déclaré).
_PROGRESS = {"authoritative": "completed", "deprecated": "obsolete"}


def _cs(value: str) -> str:
    return f"<gco:CharacterString>{escape(value)}</gco:CharacterString>"


def _code(element: str, value: str) -> str:
    return (
        f"<gmd:{element} codeList={quoteattr(f'{_CODELIST}#{element}')} "
        f"codeListValue={quoteattr(value)}>{escape(value)}</gmd:{element}>"
    )


def _keywords(words: list[str], thesaurus: tuple[str, str] | None = None) -> str:
    kws = "".join(f"<gmd:keyword>{_cs(w)}</gmd:keyword>" for w in words)
    thes = ""
    if thesaurus:
        title, date = thesaurus
        thes = (
            "<gmd:thesaurusName><gmd:CI_Citation>"
            f"<gmd:title>{_cs(title)}</gmd:title><gmd:date><gmd:CI_Date>"
            f"<gmd:date><gco:Date>{date}</gco:Date></gmd:date>"
            f"<gmd:dateType>{_code('CI_DateTypeCode', 'publication')}</gmd:dateType>"
            "</gmd:CI_Date></gmd:date></gmd:CI_Citation></gmd:thesaurusName>"
        )
    return (
        f"<gmd:descriptiveKeywords><gmd:MD_Keywords>{kws}{thes}"
        "</gmd:MD_Keywords></gmd:descriptiveKeywords>"
    )


def _party(name: str, contact: str, role: str) -> str:
    email = (
        "<gmd:contactInfo><gmd:CI_Contact><gmd:address><gmd:CI_Address>"
        f"<gmd:electronicMailAddress>{_cs(contact)}</gmd:electronicMailAddress>"
        "</gmd:CI_Address></gmd:address></gmd:CI_Contact></gmd:contactInfo>"
        if "@" in contact
        else ""
    )
    return (
        f"<gmd:CI_ResponsibleParty><gmd:organisationName>{_cs(name)}</gmd:organisationName>"
        f"{email}<gmd:role>{_code('CI_RoleCode', role)}</gmd:role></gmd:CI_ResponsibleParty>"
    )


def _opt(element: str, inner: str) -> str:
    return f"<gmd:{element}>{inner}</gmd:{element}>" if inner else ""


def _bbox(bbox: list[float] | None) -> str:
    if not bbox:
        return ""
    w, s, e, n = bbox
    return (
        "<gmd:geographicElement><gmd:EX_GeographicBoundingBox>"
        f"<gmd:westBoundLongitude><gco:Decimal>{w}</gco:Decimal></gmd:westBoundLongitude>"
        f"<gmd:eastBoundLongitude><gco:Decimal>{e}</gco:Decimal></gmd:eastBoundLongitude>"
        f"<gmd:southBoundLatitude><gco:Decimal>{s}</gco:Decimal></gmd:southBoundLatitude>"
        f"<gmd:northBoundLatitude><gco:Decimal>{n}</gco:Decimal></gmd:northBoundLatitude>"
        "</gmd:EX_GeographicBoundingBox></gmd:geographicElement>"
    )


def _temporal(start, end) -> str:
    if start is None and end is None:
        return ""
    begin = (
        f"<gml:beginPosition>{start.isoformat()}</gml:beginPosition>"
        if start
        else '<gml:beginPosition indeterminatePosition="unknown"/>'
    )
    finish = (
        f"<gml:endPosition>{end.isoformat()}</gml:endPosition>"
        if end
        else '<gml:endPosition indeterminatePosition="now"/>'
    )
    return (
        "<gmd:temporalElement><gmd:EX_TemporalExtent><gmd:extent>"
        f'<gml:TimePeriod gml:id="temporal-extent">{begin}{finish}</gml:TimePeriod>'
        "</gmd:extent></gmd:EX_TemporalExtent></gmd:temporalElement>"
    )


def _licence_text(license_id: str, license_uri: str = "") -> str:
    lic = resolve_license(license_id) if license_id else None
    return (lic.label if lic else "") or license_uri or "Conditions inconnues"


def _document(
    *,
    identifier: str,
    lang: str,
    scope: str,
    scope_name: str,
    organisation: str,
    contact: str,
    date_stamp: str,
    created: str,
    title: str,
    abstract: str,
    licence: str,
    online_url: str,
    protocol: str,
    edition: str = "",
    status: str = "",
    maintenance: str = "",
    thumbnail: str = "",
    keywords: str = "",
    topic: str = "",
    extent: str = "",
    srid: int | None = None,
    lineage: str = "",
) -> str:
    """L'ordre des éléments suit les séquences XSD de gmd (MD_Metadata, MD_DataIdentification)."""
    srs = (
        "<gmd:referenceSystemInfo><gmd:MD_ReferenceSystem><gmd:referenceSystemIdentifier>"
        f"<gmd:RS_Identifier><gmd:code>{_cs(f'EPSG:{srid}')}</gmd:code></gmd:RS_Identifier>"
        "</gmd:referenceSystemIdentifier></gmd:MD_ReferenceSystem></gmd:referenceSystemInfo>"
        if srid
        else ""
    )
    quality = (
        "<gmd:dataQualityInfo><gmd:DQ_DataQuality><gmd:scope><gmd:DQ_Scope>"
        f"<gmd:level>{_code('MD_ScopeCode', scope)}</gmd:level></gmd:DQ_Scope></gmd:scope>"
        f"<gmd:lineage><gmd:LI_Lineage><gmd:statement>{_cs(lineage)}</gmd:statement>"
        "</gmd:LI_Lineage></gmd:lineage></gmd:DQ_DataQuality></gmd:dataQualityInfo>"
        if lineage
        else ""
    )
    maintenance_info = (
        "<gmd:MD_MaintenanceInformation><gmd:maintenanceAndUpdateFrequency>"
        f"{_code('MD_MaintenanceFrequencyCode', maintenance)}"
        "</gmd:maintenanceAndUpdateFrequency></gmd:MD_MaintenanceInformation>"
        if maintenance
        else ""
    )
    browse = (
        f"<gmd:MD_BrowseGraphic><gmd:fileName>{_cs(thumbnail)}</gmd:fileName></gmd:MD_BrowseGraphic>"
        if thumbnail
        else ""
    )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        f"<gmd:MD_Metadata {_NS}>"
        f"<gmd:fileIdentifier>{_cs(identifier)}</gmd:fileIdentifier>"
        f"<gmd:language>{_code('LanguageCode', lang)}</gmd:language>"
        f"<gmd:characterSet>{_code('MD_CharacterSetCode', 'utf8')}</gmd:characterSet>"
        f"<gmd:hierarchyLevel>{_code('MD_ScopeCode', scope)}</gmd:hierarchyLevel>"
        f"<gmd:hierarchyLevelName>{_cs(scope_name)}</gmd:hierarchyLevelName>"
        f"<gmd:contact>{_party(organisation, contact, 'pointOfContact')}</gmd:contact>"
        f"<gmd:dateStamp><gco:Date>{date_stamp}</gco:Date></gmd:dateStamp>"
        f"<gmd:metadataStandardName>{_cs('ISO 19115:2003/19139')}</gmd:metadataStandardName>"
        f"<gmd:metadataStandardVersion>{_cs('1.0')}</gmd:metadataStandardVersion>"
        f"{srs}"
        "<gmd:identificationInfo><gmd:MD_DataIdentification>"
        f"<gmd:citation><gmd:CI_Citation><gmd:title>{_cs(title)}</gmd:title>"
        "<gmd:date><gmd:CI_Date>"
        f"<gmd:date><gco:Date>{created}</gco:Date></gmd:date>"
        f"<gmd:dateType>{_code('CI_DateTypeCode', 'creation')}</gmd:dateType>"
        "</gmd:CI_Date></gmd:date>"
        f"{_opt('edition', _cs(edition) if edition else '')}"
        f"<gmd:identifier><gmd:RS_Identifier><gmd:code>{_cs(identifier)}</gmd:code>"
        "</gmd:RS_Identifier></gmd:identifier>"
        "</gmd:CI_Citation></gmd:citation>"
        f"<gmd:abstract>{_cs(abstract)}</gmd:abstract>"
        f"{_opt('status', _code('MD_ProgressCode', status) if status else '')}"
        f"<gmd:pointOfContact>{_party(organisation, contact, 'owner')}</gmd:pointOfContact>"
        f"{_opt('resourceMaintenance', maintenance_info)}"
        f"{_opt('graphicOverview', browse)}"
        f"{keywords}"
        "<gmd:resourceConstraints><gmd:MD_LegalConstraints>"
        f"<gmd:useLimitation>{_cs(licence)}</gmd:useLimitation>"
        f"<gmd:accessConstraints>{_code('MD_RestrictionCode', 'otherRestrictions')}"
        "</gmd:accessConstraints>"
        f"<gmd:otherConstraints>{_cs(licence)}</gmd:otherConstraints>"
        "</gmd:MD_LegalConstraints></gmd:resourceConstraints>"
        f"<gmd:language>{_code('LanguageCode', lang)}</gmd:language>"
        f"<gmd:characterSet>{_code('MD_CharacterSetCode', 'utf8')}</gmd:characterSet>"
        f"{topic}"
        f"{_opt('extent', f'<gmd:EX_Extent>{extent}</gmd:EX_Extent>' if extent else '')}"
        "</gmd:MD_DataIdentification></gmd:identificationInfo>"
        "<gmd:distributionInfo><gmd:MD_Distribution><gmd:transferOptions><gmd:MD_DigitalTransferOptions>"
        f"<gmd:onLine><gmd:CI_OnlineResource><gmd:linkage><gmd:URL>{escape(online_url)}</gmd:URL></gmd:linkage>"
        f"<gmd:protocol>{_cs(protocol)}</gmd:protocol>"
        "</gmd:CI_OnlineResource></gmd:onLine>"
        "</gmd:MD_DigitalTransferOptions></gmd:transferOptions></gmd:MD_Distribution></gmd:distributionInfo>"
        f"{quality}"
        "</gmd:MD_Metadata>"
    )


def collection_metadata(
    *, col, bbox: list[float] | None, srid: int | None, items_url: str, publisher: str
) -> str:
    theme = resolve_inspire_theme(col.inspire_theme) if col.inspire_theme else None
    keywords = _keywords(list(col.keywords)) if col.keywords else ""
    if theme is not None:
        keywords += _keywords([theme.label], ("GEMET - INSPIRE themes, version 1.0", "2008-06-01"))
    topic = (
        f"<gmd:topicCategory><gmd:MD_TopicCategoryCode>{theme.iso_category}"
        "</gmd:MD_TopicCategoryCode></gmd:topicCategory>"
        if theme is not None
        else ""
    )
    return _document(
        identifier=col.id,
        lang=ISO639_2B.get(col.language, "fre"),
        scope="dataset",
        scope_name="dataset",
        organisation=col.producer or publisher,
        contact=col.contact,
        date_stamp=col.updated_at.date().isoformat(),
        created=col.created_at.date().isoformat(),
        title=col.title,
        abstract=col.description or col.title,
        licence=_licence_text(col.license, col.license_uri),
        online_url=items_url,
        protocol="OGC API Features",
        edition=col.version,
        maintenance=_MAINTENANCE.get(col.update_frequency, ""),
        keywords=keywords,
        topic=topic,
        extent=_bbox(bbox) + _temporal(col.temporal_start, col.temporal_end),
        srid=srid,
        lineage=col.lineage,
    )


def item_metadata(*, item, base: str, record_url: str, publisher: str) -> str:
    """I07 : fiche d'un item du catalogue (carte, app, tableau de bord, site, jeu de données).
    Une carte ou une application n'est pas un jeu de données : `MD_ScopeCode` vaut `software`
    hors `dataset`, le type précis va dans `hierarchyLevelName`."""
    return _document(
        identifier=item.pk,
        lang=ISO639_2B.get(item.language, "fre"),
        scope="dataset" if item.resourceType == "dataset" else "software",
        scope_name=item.resourceType,
        organisation=publisher,
        contact="",
        date_stamp=item.updatedAt[:10],
        created=item.date[:10],
        title=item.title,
        abstract=item.abstract or item.title,
        licence=_licence_text(item.license),
        online_url=record_url,
        protocol="OGC API Records",
        status=_PROGRESS.get(item.contentStatus, ""),
        thumbnail=f"{base}{item.thumbnailUrl}" if item.thumbnailUrl else "",
        keywords=_keywords(list(item.keywords)) if item.keywords else "",
        extent=_bbox(item.bbox),
    )
