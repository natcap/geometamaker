from __future__ import annotations
import collections
import logging
import numbers
import os
import warnings
from typing import Literal, Set, Union

import fsspec
import yaml
from osgeo import gdal, osr
from pydantic import BaseModel, ConfigDict, Field
from pydantic import model_validator
from pydantic.dataclasses import dataclass

import geometamaker
from . import utils


LOGGER = logging.getLogger('geometamaker')


def _deep_update_dict(self_dict, other_dict):
    """Update values in self_dict.

    Only keys that exist in ``self_dict`` will exist in the
    returned dict. Only values that are not empty in ``other_dict``
    will be used to replace values in ``self_dict``.

    """
    for k, v in other_dict.items():
        if k in self_dict:
            if self_dict[k] is not None and isinstance(v, collections.abc.Mapping):
                self_dict[k] = _deep_update_dict(self_dict[k], v)
            else:
                if v is not None and (v or isinstance(v, numbers.Number)):
                    self_dict[k] = v
    return self_dict


def _migrate_schema(yaml_dict, validation_error):
    """Update an invalid metadata resource to the latest data models.

    If constructing a resource from an existing metadata document
    raises validation errors, it is possible the document was created
    by an older version of geometamaker. This function looks for
    specific validation errors indicative of this and migrates
    data from the old models to the current ones.

    Args:
        yaml_dict (dict): dictionary loaded from a YAML document
        validation_error (ValidationError): Pydantic validation errors
            from trying to instantiate a resource from the ``yaml_dict``.

    """
    if yaml_dict['geometamaker_version'] == geometamaker.__version__:
        # Migration does not make sense if the version of the doc is current.
        raise validation_error
    for e in validation_error.errors():
        # Migrate vector metadata that pre-dates 'layers'
        if e['loc'] == ('data_model', 'layers') and e['type'] == 'missing':
            warnings.warn(
                "A vector 'data_model' must include 'layers'. "
                "In the future, the absence of a 'layers' attribute "
                "will raise a ValidationError",
                category=FutureWarning)
            # In the context of `describe`, these layer attributes will
            # be updated on the resource after this document is loaded.
            layer = {
                'name': '',
                'table': yaml_dict['data_model'],
                'n_features': yaml_dict['n_features']
            }
            del yaml_dict['data_model']
            del yaml_dict['n_features']
            yaml_dict['data_model'] = {'layers': [layer]}

        # Migrate metadata that pre-dates CoordinateReferenceSystem
        if e['loc'] == ('spatial', 'crs') and e['type'] == 'model_type':
            warnings.warn(
                "'spatial.crs' must be a valid dictionary or instance of "
                "CoordinateReferenceSystem. "
                "In the future, this will raise a ValidationError",
                category=FutureWarning)
            try:
                crs = CoordinateReferenceSystem(
                    epsg=yaml_dict['spatial']['crs'].split(':')[-1],
                    units=yaml_dict['spatial']['crs_units'])
            except (IndexError, KeyError):
                LOGGER.warning('Could not migrate the CRS schema', exc_info=True)
                crs = CoordinateReferenceSystem()
            yaml_dict['spatial']['crs'] = crs
            del yaml_dict['spatial']['crs_units']

    return yaml_dict


class Parent(BaseModel):
    """Parent class on which to configure validation.

    Extra attributes are forbidden because we anticipate
    users editing YML docs manually and this can help catch
    accidental edits like a typo in an attribute name.
    """

    model_config = ConfigDict(validate_assignment=True,
                              extra='forbid',
                              use_attribute_docstrings=True)


# dataclass allows positional args, BaseModel does not.
# positional args are convenient for initializing BoundingBox,
# but we could switch to BaseModel for consistency.
@dataclass(frozen=True)
class BoundingBox:
    """Class for a spatial bounding box."""

    xmin: float
    ymin: float
    xmax: float
    ymax: float

    def __iter__(self):
        """Return the bounding box as an iterator."""
        return iter([self.xmin, self.ymin, self.xmax, self.ymax])

    def to_list(self):
        """Return the bounding box as a list: [xmin, ymin, xmax, ymax]."""
        return list(self)


class CoordinateReferenceSystem(Parent):
    """Class for storing a coordinate reference system."""

    epsg: int | None = None
    """The unique EPSG identifier for a coordinate reference system."""
    wkt: str = ''
    """The Well-Known-Text representation of a coordinate reference system.

    This attribute is only used when the CRS represented by an EPSG code.
    """
    units: str = ''
    """Units of measure for coordinates in the CRS."""

    @model_validator(mode='after')
    def check_epsg_or_wkt(self):
        if not (self.epsg or self.wkt):
            raise ValueError('One of epsg or wkt must have a valid value')
        return self

    def export_wkt(self):
        """Export the Well-Known-Text string representation of the CRS."""
        if self.wkt:
            return self.wkt
        elif self.epsg:
            srs = osr.SpatialReference()
            srs.ImportFromEPSG(self.epsg)
            return srs.ExportToWkt()


class SpatialSchema(Parent):
    """Class for keeping track of spatial info."""

    model_config = ConfigDict(frozen=True)

    bounding_box: BoundingBox
    """Spatial extent [xmin, ymin, xmax, ymax]."""
    crs: CoordinateReferenceSystem | None
    """Coordinate Reference System."""


class ContactSchema(Parent):
    """Class for storing contact information of data author."""

    email: str = ''
    organization: str = ''
    individual_name: str = ''
    position_name: str = ''


class LicenseSchema(Parent):
    """Class for storing data license information."""

    # Loosely follows https://datapackage.org/profiles/2.0/dataresource.json
    path: str = ''
    """URL that describes the license."""
    title: str = ''
    """Name of a license, such as one from http://licenses.opendefinition.org/"""


class FieldSchema(Parent):
    """Metadata for a field in a table."""

    # https://datapackage.org/standard/table-schema/
    name: str
    """The name used to uniquely identify the field."""
    type: str
    """Datatype of the content of the field.

    String label of a type inferred by ``pandas.api.types.infer_dtype``

    """
    description: str = ''
    """A description of the field."""
    title: str = ''
    """A human-readable title for the field."""
    units: str = ''
    """Unit of measurement for values in the field."""


class TableSchema(Parent):
    """Class for metadata for tables."""

    # https://datapackage.org/standard/table-schema/
    fields: list[FieldSchema]
    """A list of ``FieldSchema`` objects."""
    missingValues: list = Field(default_factory=list)
    """A list of values that represent missing data."""
    primaryKey: list[str] = Field(default_factory=list)
    """A field or list of fields that uniquely identifies each row in the table."""
    foreignKeys: list[str] = Field(default_factory=list)
    """A field or list of fields that can be used to join another table.

    See https://datapackage.org/standard/table-schema/#foreignKeys
    """

    def _get_field(self, name):
        """Get an attribute by its name property.

        Args:
            name (string): to match the value of the 'name' key in a dict

        Returns:
            tuple of (list index of the matching attribute, the attribute
                dict)

        Raises:
            KeyError if no attributes exist in the resource or if the named
                attribute does not exist.

        """
        if len(self.fields) == 0:
            raise KeyError(
                f'{self} has no fields')
        for idx, field in enumerate(self.fields):
            if field.name == name:
                return idx, field
        raise KeyError(
            f'{self} has no field named {name}')

    def set_field_description(self, name, title=None, description=None,
                              units=None, type=None):
        """Define metadata for a tabular field.

        Args:
            name (str): name and unique identifier of the field
            title (str): title for the field
            description (str): description of the field
            units (str): unit of measurement for the field's values
            type (str): datatype of values in the field

        """
        idx, field = self._get_field(name)

        if title is not None:
            field.title = title
        if description is not None:
            field.description = description
        if units is not None:
            field.units = units
        if type is not None:
            field.type = type

        self.fields[idx] = field

    def get_field_description(self, name):
        """Get the attribute metadata for a field.

        Args:
            name (str): name and unique identifier of the field

        Returns:
            FieldSchema
        """
        idx, field = self._get_field(name)
        return field


class RATColumnDefn(Parent):
    """Class for metadata for a column in a raster attribute table."""
    model_config = ConfigDict(frozen=True)

    name: str
    """The name used to uniquely identify the column."""
    type: str
    """Datatype of the content of the column.

    String representation of one of ``GDALRATFieldType`` or ``OGRFieldType``.
    """
    usage: str
    """The intended use of the column.

    String representation of one of ``GDALRATFieldUsage``.
    """


class RasterAttributeTable(Parent):
    """Class for metadata for a raster attribute table."""
    model_config = ConfigDict(frozen=True)

    table_type: Literal['Thematic', 'Athematic', 'Unknown']
    """One of ``GDALRATTableType`` or Unknown."""
    columns: list[RATColumnDefn]
    """A list of column definitions in the raster attribute table."""
    rows: list[dict]
    """A list of dicts representing rows in the raster attribute table."""

    def to_dataframe(self):
        """Convert the raster attribute table to a pandas DataFrame.

        Returns:
            pandas.DataFrame: A DataFrame with one row per raster attribute
            table row. Columns follow the order of ``columns`` and their
            dtypes are inferred by pandas.

        """
        import pandas

        return pandas.DataFrame(
            self.rows, columns=[column.name for column in self.columns])

    @classmethod
    def from_gdal(cls, rat):
        """Create a RasterAttributeTable from a GDAL RAT object."""
        table_type = utils._GRTT_INT_TO_STR[rat.GetTableType()]
        columns = []
        n_cols = rat.GetColumnCount()
        for i in range(n_cols):
            columns.append(RATColumnDefn(
                name=rat.GetNameOfCol(i),
                type=utils._GFT_INT_TO_STR[rat.GetTypeOfCol(i)],
                usage=utils._GFU_INT_TO_STR[rat.GetUsageOfCol(i)]))
        rows = []
        for i in range(rat.GetRowCount()):
            row = {}
            for j in range(n_cols):
                col = columns[j]
                match col.type:
                    case 'Integer':
                        row[col.name] = rat.GetValueAsInt(i, j)
                    case 'String':
                        row[col.name] = rat.GetValueAsString(i, j)
                    case 'Real':
                        row[col.name] = rat.GetValueAsDouble(i, j)
                    case 'Boolean':
                        row[col.name] = rat.GetValueAsBoolean(i, j)
                    case 'DateTime':
                        row[col.name] = rat.GetValueAsDateTime(i, j)
                    case 'WKBGeometry':
                        row[col.name] = rat.GetValueAsWKBGeometry(i, j)
                    case _:
                        row[col.name] = rat.GetValueAsString(i, j)
            rows.append(row)
        return cls(table_type=table_type, columns=columns, rows=rows)

    @classmethod
    def from_gdal_dbf(cls, dbf_path):
        """Create a RasterAttributeTable from a DBF file."""
        vector = gdal.OpenEx(dbf_path)
        layer = vector.GetLayer()
        columns = []
        for field in layer.schema:
            name = field.GetName()
            if name == 'VALUE':
                usage = utils._GFU_INT_TO_STR[gdal.GFU_MinMax]
            elif name == 'COUNT':
                usage = utils._GFU_INT_TO_STR[gdal.GFU_PixelCount]
            # I'm not sure how standard any other fields are, so just calling
            # them all 'Generic' may be good enough.
            else:
                usage = utils._GFU_INT_TO_STR[gdal.GFU_Generic]
            columns.append(
                RATColumnDefn(
                    name=name,
                    type=field.GetTypeName(),
                    usage=usage))
        rows = []
        for feature in layer:
            row = {}
            for col in columns:
                row[col.name] = feature.GetField(col.name)
            rows.append(row)

        return cls(table_type='Unknown', columns=columns, rows=rows)


class BandSchema(Parent):
    """Class for metadata for a raster band."""

    index: int
    """The index of the band of a GDAL raster, starting at 1."""
    gdal_type: str
    """The GDAL data type of the band."""
    numpy_type: str
    """The numpy data type of the band."""
    nodata: Union[int, float, None]
    """The pixel value that represents no data in the band."""
    description: str = ''
    """A description of the band."""
    title: str = ''
    """A human-readable title for the band."""
    units: str = ''
    """Unit of measurement for the pixel values."""
    gdal_metadata: dict = {}
    """Metadata key:value pairs stored in the GDAL band object."""
    raster_attribute_table: RasterAttributeTable | None = None
    """A representation of a GDAL-readable Raster Attribute Table."""


class RasterSchema(Parent):
    """Class for metadata for raster bands."""

    bands: list[BandSchema]
    """A list of ``BandSchema`` objects."""
    pixel_size: tuple[Union[int, float], Union[int, float]]
    """The width and height of a pixel measured in ``SpatialSchema.crs_units``."""
    raster_size: Union[dict, list]
    """The width and height of the raster measured in number of pixels."""
    gdal_metadata: dict = {}
    """Metadata key:value pairs stored in the GDAL raster object."""

    def model_post_init(self, __context):
        # Migrate from previous model where we stored this as a list
        if isinstance(self.raster_size, list):
            self.raster_size = {'width': self.raster_size[0],
                                'height': self.raster_size[1]}


class LayerSchema(Parent):
    """Class for metadata for a GDAL vector's layer."""

    name: str
    """The layer name."""
    table: TableSchema = Field(default_factory=TableSchema)
    """A ``models.TableSchema`` object for describing fields in a layer's table."""
    gdal_metadata: dict = {}
    """Metadata key:value pairs stored in the GDAL layer object."""
    n_features: int
    """Number of features in the layer."""


class VectorSchema(Parent):

    layers: list[LayerSchema]
    """A list of layers in the vector.

    Geometamaker currently only supports vectors with one layer.
    """
    gdal_metadata: dict = {}
    """Metadata key:value pairs stored in the GDAL vector object."""


class Keyword(Parent):
    """Class for a Keyword."""

    model_config = ConfigDict(frozen=True)

    name: str
    """The value of the keyword."""
    vocabulary: str = ''
    """A reference to a controlled vocabulary where the keyword is defined."""
    url: str = ''
    """The canonical URL for the keyword."""
    aliases: tuple[str, ...] = ()
    """Alternate labels for the keyword that can be used instead of the name."""


class BaseMetadata(Parent):
    """A class for the things shared by Resource and Profile."""

    contact: ContactSchema = Field(default_factory=ContactSchema)
    """Contact information for the data author."""
    license: LicenseSchema = Field(default_factory=LicenseSchema)
    """Data license information."""

    def set_contact(self, organization=None, individual_name=None,
                    position_name=None, email=None):
        """Add a contact section.

        Args:
            organization (str): name of the responsible organization
            individual_name (str): name of the responsible person
            position_name (str): role or position of the responsible person
            email (str): address of the responsible organization or individual

        """
        if self.contact is None:
            self.contact = ContactSchema()
        if organization is not None:
            self.contact.organization = organization
        if individual_name is not None:
            self.contact.individual_name = individual_name
        if position_name is not None:
            self.contact.position_name = position_name
        if email is not None:
            self.contact.email = email

    def get_contact(self):
        """Get metadata from a contact section.

        Returns:
            ContactSchema

        """
        return self.contact

    def set_license(self, title=None, path=None):
        """Add a license for the dataset.

        Either or both title and path are required if there is a license.
        Call with no arguments to remove license info.

        Args:
            title (str): human-readable title of the license
            path (str): url for the license

        """
        if self.license is None:
            self.license = LicenseSchema()
        license_dict = {}
        license_dict['title'] = title if title else ''
        license_dict['path'] = path if path else ''

        # TODO: DataPackage/Resource allows for a list of licenses.
        # So far we only support one license per resource.
        self.license = LicenseSchema(**license_dict)

    def get_license(self):
        """Get ``license`` for the dataset.

        Returns:
            models.LicenseSchema

        """
        # TODO: DataPackage/Resource allows for a list of licenses.
        # So far we only support one license per resource.
        return self.license

    def replace(self, other):
        """Replace attribute values with those from another instance.

        Only attributes that exist in ``self`` will exist in the
        returned instance. Only attribute values that are not empty
        in ``other`` will be used to replace values in ``self``.

        Args:
            other (BaseMetadata)

        Returns:
            an instance of same type as ``self``

        Raises:
            TypeError if ``other`` is not an instance of BaseMetadata.

        """
        if isinstance(other, BaseMetadata):
            updated_dict = _deep_update_dict(
                self.model_dump(mode='json'), other.model_dump(mode='json'))
            obj = self.__class__(**updated_dict)
            # Private attributes are not pydantic fields.
            # They were excluded in model_dump so set them again
            obj._would_overwrite = self._would_overwrite
            return obj
        raise TypeError(f'{type(other)} is not an instance of BaseMetadata')


class Profile(BaseMetadata):
    """Class for a metadata profile.

    A Profile can store metadata properties that are likely to apply
    to more than one resource, such as ``contact`` and ``license``.

    """

    @classmethod
    def load(cls, filepath):
        """Load metadata document from a yaml file.

        Args:
            filepath (str): path to yaml file

        Returns:
            instance of the class

        """
        with fsspec.open(filepath, 'r') as file:
            yaml_string = file.read()
        yaml_dict = yaml.safe_load(yaml_string)
        return cls(**yaml_dict)

    def write(self, target_path):
        """Write profile data to a yaml file.

        Args:
            target_path (str): path to a yaml file to be written

        """
        with open(target_path, 'w', encoding='utf-8') as file:
            file.write(utils.yaml_dump(self.model_dump(mode='json')))


class BaseResource(BaseMetadata):
    """Base class for metadata for a resource.

    https://datapackage.org/standard/data-resource/
    This class borrows from the Data Package - Resource
    specification. But we have some additional properties
    that are important to us.

    All attributes are keyword-only so that we can init
    with default values, allowing the user to get a template
    with which to complete later.

    """
    _would_overwrite: bool = False
    metadata_path: str = ''
    geometamaker_version: str = ''
    """The version of geometamaker used to create this metadata resource."""

    # These are populated by geometamaker.describe()
    bytes: int = 0
    """File size of the resource in bytes."""
    format: str = ''
    """File format of the resource."""
    uid: str = ''
    """Unique identifier for the resource."""
    path: str = ''
    """Path to the resource being described."""
    scheme: str = ''
    """File protocol for opening the resource."""
    type: str = ''
    """The type of resource being described."""
    last_modified: str = ''
    """Last modified time of the file at ``path``."""

    # These are not populated by geometamaker.describe(),
    # and should have setters & getters
    citation: str = ''
    """A citation for the resource."""
    description: str = ''
    """A text description of the resource."""
    doi: str = ''
    """A digital object identifier for the resource."""
    edition: str = ''
    """A string representing the edition, or version, of the resource."""
    keywords: Set[Keyword | str] = Field(default_factory=set)
    """A set of keywords that describe the subject-matter of the resource."""
    lineage: str = ''
    """A text description of how the resource was created."""
    placenames: list[str] = Field(default_factory=list)
    """A list of geographic places associated with the resource."""
    purpose: str = ''
    """The author's stated purpose for the resource."""
    title: str = ''
    """The title of the resource."""
    url: str = ''
    """A URL where the resource is available."""
    spatial: SpatialSchema | None = None
    """An object for describing spatial properties of the resource."""

    def set_title(self, title):
        """Add a title for the dataset.

        Args:
            title (str)

        """
        self.title = title

    def get_title(self):
        """Get the title for the dataset."""
        return self.title

    def set_description(self, description):
        """Add a description for the dataset.

        Args:
            description (str)

        """
        self.description = description

    def get_description(self):
        """Get the description for the dataset."""
        return self.description

    def set_citation(self, citation):
        """Add a citation string for the dataset.

        Args:
            citation (str)

        """
        self.citation = citation

    def get_citation(self):
        """Get the citation for the dataset."""
        return self.citation

    def set_doi(self, doi):
        """Add a doi string for the dataset.

        Args:
            doi (str)

        """
        self.doi = doi

    def get_doi(self):
        """Get the doi for the dataset."""
        return self.doi

    def set_edition(self, edition):
        """Set the edition for the dataset.

        Args:
            edition (str): version of the cited resource

        """
        self.edition = edition

    def get_edition(self):
        """Get the edition of the dataset.

        Returns:
            str or ``None`` if ``edition`` does not exist.

        """
        return self.edition

    def set_keywords(self, keywords):
        """Describe a dataset with a list of keywords.

        Args:
            keywords (list): sequence of strings

        """
        self.keywords = keywords

    def get_keywords(self, include_aliases=False):
        """Get the keyword strings describing the dataset.

        Args:
            include_aliases (boolean): if true include keyword aliases in the
                returned list

        Returns:
            list

        """
        keywords = []
        if self.keywords:
            for keyword in self.keywords:
                if isinstance(keyword, Keyword):
                    keywords.append(keyword.name)
                    if include_aliases:
                        keywords.extend(keyword.aliases)
                elif isinstance(keyword, str):
                    keywords.append(keyword)
        return keywords

    def set_lineage(self, statement):
        """Set the lineage statement for the dataset.

        Args:
            statement (str): general explanation describing the lineage or
                provenance of the dataset

        """
        self.lineage = statement

    def get_lineage(self):
        """Get the lineage statement of the dataset.

        Returns:
            str

        """
        return self.lineage

    def set_placenames(self, placenames):
        """Describe the geography of a dataset with a list of placenames.

        Args:
            places (list): sequence of strings

        """
        self.placenames = placenames

    def get_placenames(self):
        """Get the placenames describing the dataset.

        Returns:
            list

        """
        return self.placenames

    def set_purpose(self, purpose):
        """Add a purpose for the dataset.

        Args:
            purpose (str): description of the purpose of the source dataset

        """
        self.purpose = purpose

    def get_purpose(self):
        """Get ``purpose`` for the dataset.

        Returns:
            str

        """
        return self.purpose

    def set_url(self, url):
        """Add a url for the dataset.

        Args:
            url (str)

        """
        self.url = url

    def get_url(self):
        """Get the url for the dataset."""
        return self.url

    def write(self, workspace=None, backup=True):
        """Write metadata yaml to disk.

        This creates sidecar files with '.yml'
        appended to the full filename of the data source. For example,

        - 'myraster.tif'
        - 'myraster.tif.yml'

        For a ``CollectionResource``, the name of the target YML document can
        be specified with the ``target_filename`` argument of
        ``describe_collection``.

        Args:
            workspace (str): if ``None``, files write to the same location
                as the source data. If not ``None``, a path to a local directory
                to write the file. Use this option if the source data is not on
                the local filesystem.
            backup (bool): whether to write a backup of a pre-existing metadata
                file before ovewriting it in cases where that file is not a valid
                geometamaker document.

        """
        if workspace is None:
            target_path = self.metadata_path
        else:
            target_path = os.path.join(
                workspace, os.path.basename(self.metadata_path))

        if self._would_overwrite and backup and os.path.exists(target_path):
            backup_path = f'{target_path}.bak'
            LOGGER.info(
                f'Backing up existing metadata file to {backup_path}')
            os.rename(target_path, backup_path)

        with open(target_path, 'w', encoding='utf-8') as file:
            file.write(utils.yaml_dump(self._dump_for_write()))

    def _dump_for_write(self):
        return self.model_dump(
            mode='json',  # 'python' cannot serialize sets containing models
            exclude={'metadata_path'})


class Resource(BaseResource):
    """
    Metadata class for general-purpose resources.

    This class extends `BaseResource` and provides metadata for a single file
    or dataset, including encoding and source file references. It serves as a
    base for more specific resource types (e.g., table, raster, vector,
    archive) and is typically initialized by `describe()`.
    """

    encoding: str = ''
    """File encoding of the resource."""
    sources: list[str] = Field(default_factory=list)
    """A list of files which comprise the dataset or resource."""

    def model_post_init(self, __context):
        self.metadata_path = self._default_metadata_path()
        self.geometamaker_version: str = geometamaker.__version__
        self.path = self.path.replace('\\', '/')
        self.sources = [x.replace('\\', '/') for x in self.sources]

    def _default_metadata_path(self):
        return f'{self.path}.yml'


class TableResource(Resource):
    """Class for metadata for a table resource."""

    data_model: TableSchema = Field(default_factory=TableSchema)
    """A ``models.TableSchema`` object for describing fields."""

    def _get_fields(self):
        return self.data_model.fields

    def get_field_description(self, name):
        """Get the attribute metadata for a field.

        Args:
            name (str): name and unique identifier of the field

        Returns:
            FieldSchema
        """
        return self.data_model.get_field_description(name)

    def set_field_description(self, name, title=None, description=None,
                              units=None, type=None):
        """Define metadata for a tabular field.

        Args:
            name (str): name and unique identifier of the field
            title (str): title for the field
            description (str): description of the field
            units (str): unit of measurement for the field's values
            type (str): datatype of values in the field

        """
        self.data_model.set_field_description(
            name, title, description, units, type)

    def set_spatial(self, spatial: SpatialSchema):
        """Set spatial properties of a resource."""
        self.spatial = spatial


class ArchiveResource(Resource):
    """Class for metadata for an archive resource."""

    compression: str = ''
    """The compression method used to create the archive."""

    def set_spatial(self, spatial: SpatialSchema):
        """Set spatial properties of a resource."""
        self.spatial = spatial


class CollectionItemSchema(Parent):
    """Class for metadata for collection items."""
    path: str = ''
    """Path to the resource being described."""
    description: str = ''
    """A text description of the resource."""
    metadata: str = ''
    """Path to metadata document describing resource"""


class CollectionResource(BaseResource):
    """Class for metadata for a collection resource.

    In the spatial properties of a collection, the bounding box is the
    union of the bounding boxes of all the items in the collection.
    If all items share the same CRS, the collection's bounding box
    will match that CRS. If items use a different CRS from each other,
    bounding boxes are transformed to WGS84 before unioning.
    """

    items: list[CollectionItemSchema] = Field(default_factory=list)
    """Files in collection."""

    def model_post_init(self, __context):
        self.metadata_path = self._default_metadata_path()
        self.geometamaker_version: str = geometamaker.__version__
        self.path = self.path.replace('\\', '/')

    def _default_metadata_path(self):
        """Add -metadata tag"""
        return f'{self.path}-metadata.yml'

    def set_spatial(self, spatial: SpatialSchema):
        """Set spatial properties of a resource."""
        self.spatial = spatial


class VectorResource(Resource):
    """Class for metadata for a vector resource."""

    data_model: VectorSchema
    """An object for describing vector properties and layers."""
    spatial: SpatialSchema
    """An object for describing spatial properties of a GDAL dataset."""

    def _get_fields(self):
        return self.data_model.layers[0].table.fields

    def get_field_description(self, name):
        """Get the attribute metadata for a field.

        Args:
            name (str): name and unique identifier of the field

        Returns:
            FieldSchema
        """
        return self.data_model.layers[0].table.get_field_description(name)

    def set_field_description(self, name, title=None, description=None,
                              units=None, type=None):
        """Define metadata for a tabular field.

        Args:
            name (str): name and unique identifier of the field
            title (str): title for the field
            description (str): description of the field
            units (str): unit of measurement for the field's values
            type (str): datatype of values in the field

        """
        self.data_model.layers[0].table.set_field_description(
            name, title, description, units, type)


class RasterResource(Resource):
    """Class for metadata for a raster resource."""

    data_model: RasterSchema
    """An object for describing raster properties and bands."""
    spatial: SpatialSchema
    """An object for describing spatial properties of a GDAL dataset."""

    def set_band_description(self, band_number, title=None,
                             description=None, units=None):
        """Define metadata for a raster band.

        Args:
            band_number (int): a raster band index, starting at 1
            title (str): title for the raster band
            description (str): description of the raster band
            units (str): unit of measurement for the band's pixel values

        """
        idx = band_number - 1
        band = self.data_model.bands[idx]

        if title is not None:
            band.title = title
        if description is not None:
            band.description = description
        if units is not None:
            band.units = units

        self.data_model.bands[idx] = band

    def get_band_description(self, band_number):
        """Get the metadata for a band.

        Args:
            band_number (int): a raster band index, starting at 1

        Returns:
            BandSchema

        """
        return self.data_model.bands[band_number - 1]

    def get_rat(self, band_number):
        """Get the raster attribute table for a band, if it exists.

        Args:
            band_number (int): a raster band index, starting at 1

        Returns:
            RasterAttributeTable or None if no RAT exists for the band

        """
        return self.data_model.bands[band_number - 1].raster_attribute_table
