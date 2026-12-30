Release History
===============

Unreleased Changes
------------------
* Added a ``to_dataframe()`` method to ``RasterAttributeTable`` to convert
  raster attribute table metadata to a ``pandas.DataFrame``.
  https://github.com/natcap/geometamaker/issues/139
* Added a ``Dockerfile`` and a GitHub Actions workflow that builds
  Docker and Apptainer containers for ``geometamaker``. Containers are
  published to the GitHub container registry for pushes to ``main`` and
  for tags.
  https://github.com/natcap/geometamaker/issues/133

0.4.1 (2026-12-07)
------------------
* Enabled the ``geometamaker`` CLI when the package itself is invoked
  from the command-line: ``python -m geometamaker <args>``.
  https://github.com/natcap/geometamaker/issues/152
* When a raster band is being described, always transfer pre-existing
  title, description, and units metadata to the new metadata resource
  even if other band attributes like datatype or nodata values have
  changed. This also fixes a bug where a `nan` nodata value was unintentionally
  preventing this metadata transfer.
  https://github.com/natcap/geometamaker/issues/154

0.4.0 (2026-09-04)
------------------
* Updated the data model for keywords. The ``keyword`` attribute
  can contain strings, as it could previously, or instances of
  ``geometamaker.models.Keyword``.
  https://github.com/natcap/geometamaker/issues/119
* Updated the data model for storing coordinate reference systems.
  A ``crs`` attribute is now an instance of
  ``geometamaker.models.CoordinateReferenceSystem``.
  https://github.com/natcap/geometamaker/issues/88
* Added ``geometamaker.load`` which can read a metadata YML file and
  instantiate a resource of the appropriate type. This is faster than
  calling ``geometamaker.describe`` on the original dataset, but ``load``
  will not keep the metadata in sync with properties of the dataset while
  ``describe`` will. https://github.com/natcap/geometamaker/issues/111
* Fixed a bug where describing a CSV that was encoded with a UTF-8
  byte-order-mark would raise a KeyError when accessing the first field.
  https://github.com/natcap/geometamaker/issues/143

0.3.3 (2026-06-08)
------------------
* Fixed a bug where a raster attribute table stored in a DBF file
  would be ignored during ``describe`` if using GDAL < 3.11.0.
  https://github.com/natcap/geometamaker/issues/140

0.3.2 (2026-05-19)
------------------
* ``pandas`` replaces ``frictionless`` for reading tabular data. Supported
  file formats for tables are limited to files with '.csv' or '.tsv' extensions.
  https://github.com/natcap/geometamaker/issues/130

0.3.1 (2026-04-13)
------------------
* Version 0.3.0 was unintentionally incompatible with GDAL < 3.12.0. 
  This bugfix restores compatibility and adds tests against GDAL 3.11
  and GDAL 3.12. https://github.com/natcap/geometamaker/issues/132

0.3.0 (2026-04-10)
------------------
* Fixed a bug where extra attributes returned from frictionless
  would cause a ValidationError when instantiating a ``Resource``.
  https://github.com/natcap/geometamaker/issues/128
* Removed the ``encoding`` value when describing raster or vector
  datasets as they are generally binary files and the value that was
  given did not reflect a true encoding even for the attribute table
  of a GDAL vector. https://github.com/natcap/geometamaker/issues/121
* Added an optional ``spatial`` attribute for tables, archives, and
  collections. The ``spatial`` attribute for rasters and vectors remains
  required. Spatial information for Collections represents the union of the
  bounding boxes of all items within a collection. Table and archive resources
  have no spatial information by default, but the attributes can be set manually.
  https://github.com/natcap/geometamaker/issues/93
* Added a positive feedback message to ``geometamaker validate <filepath>``
  indicating that the file passed validation. Previously, no output was emitted
  unless there were validation errors.
  https://github.com/natcap/geometamaker/issues/105
* Added read support for a GDAL Raster Attribute Table. If it exists, the
  table will be included as band metadata under the 'raster_attribute_table'
  key. It can be retrieved by the ``get_rat`` method of a ``RasterResource``
  instance. https://github.com/natcap/geometamaker/issues/25
* Changed the default path to write a collection's metadata document. The
  document will now be created within the directory being described, rather
  than as a sibling of the directory.
  https://github.com/natcap/geometamaker/issues/126
* Added a ``target_filename`` parameter to ``describe_collection`` and
  the ``-o`` or ``--output`` option to ``geometamaker describe``. These
  parameters are optional and allow users to specify the target filename
  of the YML document that will be created for a collection.
  https://github.com/natcap/geometamaker/issues/125
* Fixed a bug where ``describe_collection`` would improperly try to add
  metadata to a DBF sidecar file as if it was a standalone dataset.
  https://github.com/natcap/geometamaker/issues/124
* The Natural Capital Project changed its name to the Natural Capital Alliance.
  References to the old name and website URL have been updated to reflect
  this change. https://github.com/natcap/geometamaker/issues/115

0.2.1 (2026-02-02)
------------------
* Make sure that the option to compute band statistics will include
  STATISTICS_VALID_PERCENT. https://github.com/natcap/geometamaker/issues/106
* Improve the error message if frictionless raises an exception while
  trying to detect a filetype.
  https://github.com/natcap/geometamaker/issues/107
* Fixed bug where non-ascii characters in filepaths raised an exception
  in ``describe``. https://github.com/natcap/geometamaker/issues/112

0.2.0 (2025-07-22)
------------------
* Allow CLI to ``describe`` remote datasets.
  https://github.com/natcap/geometamaker/issues/78
* Add support for describing tar gzip files in the same manner as zip
  archives. https://github.com/natcap/geometamaker/issues/26
* Metadata documents for raster and vector datasets now include metadata
  key:value pairs that are defined on the GDAL raster, band, vector, and
  layer objects. https://github.com/natcap/geometamaker/issues/68
* Added an option to compute raster band statistics when calling ``describe``.
  Statistics are included in the ``gdal_metadata`` section of metadata documents.
  https://github.com/natcap/geometamaker/issues/77
* Vector metadata documents now include a 'data_model.layers' section
  for properties of the dataset that are specific to the layer.
  Existing metadata documents can be migrated to this new schema by
  calling ``describe`` on the vector dataset. GeoMetaMaker still only
  supports describing metadata for the first layer in a vector dataset.
  https://github.com/natcap/geometamaker/issues/28
* Add support for describing folders as collections, generating a single
  metadata file listing contained files along with their descriptions and
  metadata. https://github.com/natcap/geometamaker/issues/66
* ``describe_dir`` has been deprecated as this functionality can be achieved
  with ``describe_collection``. https://github.com/natcap/geometamaker/issues/98
* Existing attributes are now preserved when calling
  ``describe_collection`` on collection with existing metadata.
  https://github.com/natcap/geometamaker/issues/95
* Removed the ``profile`` argument to ``describe``. ``set_contact`` and
  ``set_license`` can still be used to set those metadata properties.
  ``Config`` can still be used to create and store a default profile.
  https://github.com/natcap/geometamaker/issues/92
* If an invalid metadata document exists when a dataset or collection is
  described, do not prevent creation of a new metadata document.
  Invalid/incompatible documents will be renamed by adding a '.bak' extension
  before the new metadata document replaces them.
  https://github.com/natcap/geometamaker/issues/89
* ``geometamaker describe``, when given a directory, will create a
  "-metadata.yml" document for that directory, as well as metadata documents
  for all datasets within.
  https://github.com/natcap/geometamaker/issues/94
* ``geometamaker.validate_dir`` was updated to use the ``depth`` argument
  instead of ``recursive``.
* If ``describe`` is called on a directory, a helpful error message is raised.
  https://github.com/natcap/geometamaker/issues/98


0.1.2 (2025-02-05)
------------------
* Declared dependencies in ``pyproject.toml`` to facilitate pip installs.

0.1.1 (2025-02-04)
------------------
* Fixed a bug where rasters without a defined nodata value could not be
  described. https://github.com/natcap/geometamaker/issues/70
* All YAML documents will be written as UTF-8 encoded files.
  https://github.com/natcap/geometamaker/issues/71
* Fixed a bug in formatting of validation messages about nested attributes
  https://github.com/natcap/geometamaker/issues/65
* Added exception handling to make validating directories more resilient to
  unreadable yaml files. https://github.com/natcap/geometamaker/issues/62

0.1.0 (2025-01-10)
------------------
* First release!
