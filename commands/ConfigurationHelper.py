import adsk.core
import os
import re
import json
import hashlib
from json import encoder

from .BaseLogger import logger
from .Statics import *

# set format of float values
encoder.FLOAT_REPR = lambda o: format(o, '.6f')

defaultConfiguration = {}  # contains the default configuration
projectConfiguration = {}  # project specific configuration
configurationChanged = False  # indicator if the configuration has changed
editDefaultsMode = False  # true if only defaults should be edited otherwise false


def getConfigurationDirectory():
    # render path name
    appPath = os.path.dirname(os.path.abspath(__file__))
    configPath = os.path.join(appPath, "config")

    # create directory
    os.makedirs(configPath, 0o777, True)

    # return path name
    return configPath


def getProjectConfigurationDirectory():
    projectConfigPath = os.path.join(getConfigurationDirectory(), "projects")
    os.makedirs(projectConfigPath, 0o777, True)
    return projectConfigPath


def _sanitizeFileName(value):
    if value is None:
        return "unknown"

    value = str(value).strip()
    if not value:
        return "unknown"

    value = re.sub(r"[^A-Za-z0-9._ -]+", "_", value)
    value = value.replace(" ", "_")
    return value[:120]


def _getDocumentIdentity(document):
    if not document:
        return "defaults"

    projectName = "Local"
    documentName = "Unnamed"
    identitySource = None

    try:
        dataFile = document.dataFile
    except:
        dataFile = None

    if dataFile:
        try:
            projectName = dataFile.parentProject.name or projectName
        except:
            pass

        try:
            documentName = dataFile.name or documentName
        except:
            pass

        try:
            identitySource = dataFile.id
        except:
            identitySource = None

        if not identitySource:
            try:
                identitySource = dataFile.versionId
            except:
                identitySource = None
    else:
        try:
            documentName = document.name or documentName
        except:
            pass

    if not identitySource:
        identitySource = projectName + "|" + documentName

    digest = hashlib.sha1(str(identitySource).encode("utf-8")).hexdigest()[:12]
    fileName = "{}__{}__{}.json".format(
        _sanitizeFileName(projectName),
        _sanitizeFileName(documentName),
        digest
    )

    return fileName


def getProjectConfigurationPath(document):
    return os.path.join(getProjectConfigurationDirectory(), _getDocumentIdentity(document))


def _loadJsonFromFile(filePath):
    if not os.path.exists(filePath):
        return {}

    with open(filePath, "r", encoding="utf-8") as jsonFile:
        return json.load(jsonFile)


def _writeJsonToFile(filePath, data):
    directory = os.path.dirname(filePath)
    os.makedirs(directory, 0o777, True)

    with open(filePath, "w", encoding="utf-8") as jsonOutFile:
        json.dump(data, jsonOutFile, indent=4)
        jsonOutFile.flush()


def _migrateStructureEntries(configuration, configurationName):
    modified = False

    stepValues = configuration.get(CONF_STEP_STRUCTURE_KEY, [])
    if UI_STRUCTURE_ONE_FILE_PER_COMPONENT_VALUE_DEPRECATED in stepValues:
        logger.warning(
            "Found deprecated entry in %s step structure. Updating it from %s to %s.",
            configurationName,
            UI_STRUCTURE_ONE_FILE_PER_COMPONENT_VALUE_DEPRECATED,
            UI_STRUCTURE_ONE_FILE_PER_COMPONENT_VALUE
        )
        stepValues.remove(UI_STRUCTURE_ONE_FILE_PER_COMPONENT_VALUE_DEPRECATED)
        if UI_STRUCTURE_ONE_FILE_PER_COMPONENT_VALUE not in stepValues:
            stepValues.append(UI_STRUCTURE_ONE_FILE_PER_COMPONENT_VALUE)
        configuration[CONF_STEP_STRUCTURE_KEY] = stepValues
        modified = True

    f3dValues = configuration.get(CONF_F3D_STRUCTURE_KEY, [])
    if UI_STRUCTURE_ONE_FILE_PER_COMPONENT_VALUE_DEPRECATED in f3dValues:
        logger.warning(
            "Found deprecated entry in %s f3d structure. Updating it from %s to %s.",
            configurationName,
            UI_STRUCTURE_ONE_FILE_PER_COMPONENT_VALUE_DEPRECATED,
            UI_STRUCTURE_ONE_FILE_PER_COMPONENT_VALUE
        )
        f3dValues.remove(UI_STRUCTURE_ONE_FILE_PER_COMPONENT_VALUE_DEPRECATED)
        if UI_STRUCTURE_ONE_FILE_PER_COMPONENT_VALUE not in f3dValues:
            f3dValues.append(UI_STRUCTURE_ONE_FILE_PER_COMPONENT_VALUE)
        configuration[CONF_F3D_STRUCTURE_KEY] = f3dValues
        modified = True

    return modified


def _mergeMissingKeys(targetConfiguration, sourceConfiguration, configurationName):
    modified = False

    for key in sourceConfiguration:
        if key not in targetConfiguration:
            targetConfiguration[key] = sourceConfiguration[key]
            logger.debug("%s = %s added to %s", key, sourceConfiguration[key], configurationName)
            modified = True

    return modified


def writeDefaultConfiguration():
    global defaultConfiguration

    filePath = os.path.join(getConfigurationDirectory(), CONF_DEFAULT_CONFIG_NAME)
    _writeJsonToFile(filePath, defaultConfiguration)
    logger.info("Configuration written to %s", filePath)


def writeProjectConfiguration(document):
    global projectConfiguration
    global configurationChanged

    if not document:
        logger.warning("No document available. Skipping project configuration write.")
        return

    filePath = getProjectConfigurationPath(document)
    _writeJsonToFile(filePath, projectConfiguration)
    configurationChanged = False
    logger.info("Project configuration written to %s", filePath)


def getDefaultConfiguration(key, staticValue):
    global defaultConfiguration

    # get default value
    value = defaultConfiguration.get(key)
    logger.debug("default value: %s", value)

    # check if default is available
    if value is None or value == "":
        # use static value because default configuration is broken
        value = staticValue
        logger.debug("static value: %s", value)

    return value


def writeConfiguration(document, group, key):
    global editDefaultsMode
    global configurationChanged

    if editDefaultsMode:
        logger.debug("editDefaultsMode is enabled: redirect to writeDefaultConfiguration()")
        writeDefaultConfiguration()
        return

    if configurationChanged:
        writeProjectConfiguration(document)
    else:
        logger.debug("No project configuration changes to write")


def getConfiguration(key):
    global defaultConfiguration
    global projectConfiguration
    global editDefaultsMode

    value = None

    if not editDefaultsMode:
        try:
            # try to get value from recent changes
            value = projectConfiguration[key]
        except:
            # use default values
            value = defaultConfiguration.get(key, "")
    else:
        logger.debug("editDefaultsMode is enabled: default settings are used")
        value = defaultConfiguration.get(key, "")

    return value


def setDefaultConfiguration(key, value):
    global defaultConfiguration

    logger.debug("setting default for %s from >%s< to >%s<", key, getConfiguration(key), value)
    defaultConfiguration[key] = value


def setConfiguration(key, value):
    global editDefaultsMode
    global projectConfiguration
    global configurationChanged

    if not editDefaultsMode:
        logger.debug("setting %s from >%s< to >%s<", key, getConfiguration(key), value)
        projectConfiguration[key] = value
        configurationChanged = True
    else:
        logger.debug("editDefaultsMode is enabled: redirect to setDefaultConfiguration(key,value)")
        setDefaultConfiguration(key, value)


def resetConfiguration():
    global defaultConfiguration
    global configurationChanged
    global projectConfiguration
    global editDefaultsMode

    # reset data from last run
    defaultConfiguration = {}
    projectConfiguration = {}
    configurationChanged = False
    editDefaultsMode = False


def initializeConfiguration(document, attributeGroup, attributeKey, generatedConfiguration):
    # configuration dictionaries
    global defaultConfiguration
    global projectConfiguration
    global configurationChanged
    global editDefaultsMode

    resetConfiguration()

    # load default configuration
    logger.debug("loading defaults")
    defaultFilePath = os.path.join(getConfigurationDirectory(), CONF_DEFAULT_CONFIG_NAME)

    try:
        defaultConfiguration = _loadJsonFromFile(defaultFilePath)
        if defaultConfiguration:
            logger.debug("default configuration loaded from %s", defaultFilePath)
    except:
        logger.warning("Could not find or load %s", defaultFilePath)
        defaultConfiguration = {}

    # no defaults found?
    if len(defaultConfiguration) == 0:
        defaultConfiguration = generatedConfiguration.copy()
        writeDefaultConfiguration()
        logger.info("New %s file created in %s", CONF_DEFAULT_CONFIG_NAME, getConfigurationDirectory())

    generatedVersion = generatedConfiguration.get(CONF_VERSION_KEY)
    logger.debug("generateVersion: %s", generatedVersion)
    logger.debug("defaultConfiguration.get(CONF_VERSION_KEY): %s", defaultConfiguration.get(CONF_VERSION_KEY))

    modified = False

    if generatedVersion != defaultConfiguration.get(CONF_VERSION_KEY):
        logger.info("Default configuration is outdated")

    if _mergeMissingKeys(defaultConfiguration, generatedConfiguration, "default configuration"):
        modified = True

    if defaultConfiguration.get(CONF_VERSION_KEY) != generatedVersion:
        defaultConfiguration[CONF_VERSION_KEY] = generatedVersion
        modified = True

    if _migrateStructureEntries(defaultConfiguration, "default"):
        modified = True

    if modified:
        writeDefaultConfiguration()

    if document:
        projectConfigurationPath = getProjectConfigurationPath(document)

        try:
            projectConfiguration = _loadJsonFromFile(projectConfigurationPath)
            if projectConfiguration:
                logger.info("project configuration loaded from %s", projectConfigurationPath)
            else:
                logger.debug("no project configuration found in %s", projectConfigurationPath)
        except:
            projectConfiguration = {}
            logger.debug("no project configuration found in %s", projectConfigurationPath)

        projectModified = False

        if _migrateStructureEntries(projectConfiguration, "project"):
            projectModified = True

        # Keep project config as a full JSON config for simplicity.
        if _mergeMissingKeys(projectConfiguration, defaultConfiguration, "project configuration"):
            projectModified = True

        if projectModified:
            configurationChanged = True
            writeProjectConfiguration(document)
    else:
        editDefaultsMode = True
        logger.debug("Edit defaults mode enabled")


def saveConfigurationInDocument(document, description):
    global configurationChanged

    if configurationChanged:
        writeProjectConfiguration(document)
        configurationChanged = False


def logConfiguration():
    # Get the project value for each key in the default configuration. If no project value is defined, defaults are used
    for key in defaultConfiguration:
        logger.info("%s = %s", key, getConfiguration(key))


def showSaveConfigWarning():
    global configurationChanged

    if configurationChanged:
        app = adsk.core.Application.get()
        ui = app.userInterface

        ui.messageBox("ExportIt configuration has changed. The configuration is stored in JSON files immediately. Save your design only if you also want to persist CAD changes.")
        logger.info("ExportIt configuration has changed. JSON configuration has been written.")
        configurationChanged = False