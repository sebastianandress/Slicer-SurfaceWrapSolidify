import os
import unittest
import vtk, qt, ctk, slicer
from slicer.ScriptedLoadableModule import *
import logging

class SegmentEditorWrapSolidify(ScriptedLoadableModule):
  """Uses ScriptedLoadableModule base class, available at:
  https://github.com/Slicer/Slicer/blob/master/Base/Python/slicer/ScriptedLoadableModule.py
  """

  def __init__(self, parent):
    import string
    ScriptedLoadableModule.__init__(self, parent)
    self.parent.title = "SegmentEditorWrapSolidify"
    self.parent.categories = ["Segmentation"]
    self.parent.dependencies = []
    self.parent.contributors = ["Sebastian Andress (LMU Munich)"]
    self.parent.hidden = True
    self.parent.helpText = "This hidden module registers the segment editor effect."
    self.parent.helpText += self.getDefaultModuleDocumentationLink()
    self.parent.acknowledgementText = """
      This filter was created by Sebastian Andress (LMU University Hospital Munich, Germany, Department of General-, Trauma- and Reconstructive Surgery).
      """
    slicer.app.connect("startupCompleted()", self.registerEditorEffect)

  def registerEditorEffect(self):
    import qSlicerSegmentationsEditorEffectsPythonQt as qSlicerSegmentationsEditorEffects
    instance = qSlicerSegmentationsEditorEffects.qSlicerSegmentEditorScriptedEffect(None)
    effectFilename = os.path.join(os.path.dirname(__file__), self.__class__.__name__+'Lib/SegmentEditorEffect.py')
    instance.setPythonSource(effectFilename.replace('\\','/'))
    instance.self().register()

# class SegmentEditorWrapSolidifyWidget(ScriptedLoadableModuleWidget):

#   def setup(self):
#     ScriptedLoadableModuleWidget.setup(self)

class SegmentEditorWrapSolidifyTest(ScriptedLoadableModuleTest):
  """
  This is the test case for your scripted module.
  Uses ScriptedLoadableModuleTest base class, available at:
  https://github.com/Slicer/Slicer/blob/master/Base/Python/slicer/ScriptedLoadableModule.py

  The tests use synthetic phantoms (no data download is needed):
  - "cavities" phantom: solid sphere that contains a large cavity and a small cavity,
    connected to each other by a narrow channel. The cavities are not connected to the outside.
  - "cup" phantom: solid sphere that contains a cavity, which is connected to the outside by an opening.
  """

  # Phantom geometry (in voxels, voxel size is 1mm)
  PHANTOM_SIZE = 84
  BODY_RADIUS = 36.0
  MAIN_CAVITY_RADIUS = 16.0
  MAIN_CAVITY_OFFSET = -12.0
  SIDE_CAVITY_RADIUS = 10.0
  SIDE_CAVITY_OFFSET = 20.0
  CHANNEL_RADIUS = 2.5
  CUP_CAVITY_RADIUS = 16.0
  CUP_CAVITY_OFFSET = -14.0
  CUP_OPENING_RADIUS = 4.0

  def setUp(self):
    """ Do whatever is needed to reset the state - typically a scene clear will be enough.
    """
    slicer.mrmlScene.Clear(0)

  def runTest(self):
    """Run as few or as many tests as needed here.
    """
    self.setUp()
    self.test_UserInterface()
    self.setUp()
    self.test_RegionOuterSurface()
    self.setUp()
    self.test_RegionOuterSurfaceCarveHoles()
    self.setUp()
    self.test_RegionLargestCavity()
    self.setUp()
    self.test_RegionLargestCavitySplitCavities()
    self.setUp()
    self.test_RegionCustomSegment()
    self.setUp()
    self.test_CreateShell()
    self.setUp()
    self.test_CreateShellPreserveCracks()
    self.setUp()
    self.test_OutputTypes()

  # ------------------------------------------------------------------
  # Helper functions

  @staticmethod
  def _sphereVolume(radius):
    import math
    return 4.0 / 3.0 * math.pi * radius ** 3

  def _createPhantomArray(self, phantomType):
    """Returns numpy array (indexed as k, j, i) that is 1 inside the phantom and 0 elsewhere."""
    import numpy as np
    n = self.PHANTOM_SIZE
    c = n / 2.0
    z, y, x = np.indices((n, n, n))
    x = x - c
    y = y - c
    z = z - c
    radialDistanceFromXAxis2 = y ** 2 + z ** 2
    solid = (x ** 2 + radialDistanceFromXAxis2) <= self.BODY_RADIUS ** 2
    if phantomType == "solid":
      pass
    elif phantomType == "cavities":
      mainCavity = ((x - self.MAIN_CAVITY_OFFSET) ** 2 + radialDistanceFromXAxis2) <= self.MAIN_CAVITY_RADIUS ** 2
      sideCavity = ((x - self.SIDE_CAVITY_OFFSET) ** 2 + radialDistanceFromXAxis2) <= self.SIDE_CAVITY_RADIUS ** 2
      channel = ((radialDistanceFromXAxis2 <= self.CHANNEL_RADIUS ** 2)
        & (x >= self.MAIN_CAVITY_OFFSET) & (x <= self.SIDE_CAVITY_OFFSET))
      solid = solid & ~mainCavity & ~sideCavity & ~channel
    elif phantomType == "cup":
      cavity = ((x - self.CUP_CAVITY_OFFSET) ** 2 + radialDistanceFromXAxis2) <= self.CUP_CAVITY_RADIUS ** 2
      opening = (radialDistanceFromXAxis2 <= self.CUP_OPENING_RADIUS ** 2) & (x <= self.CUP_CAVITY_OFFSET)
      solid = solid & ~cavity & ~opening
    else:
      raise ValueError("Unknown phantom type: " + phantomType)
    return solid.astype(np.uint8)

  def _setUpPhantom(self, phantomType):
    """Create a phantom and a segment editor that has the Wrap Solidify effect activated.
    The created segmentation contains a single segment (named "phantom"), which is the selected segment.
    """
    phantomArray = self._createPhantomArray(phantomType)
    self.volumeNode = slicer.util.addVolumeFromArray(phantomArray * 100, name=phantomType)

    self.segmentationNode = slicer.mrmlScene.AddNewNodeByClass("vtkMRMLSegmentationNode")
    self.segmentationNode.CreateDefaultDisplayNodes()
    self.segmentationNode.SetReferenceImageGeometryParameterFromVolumeNode(self.volumeNode)
    self.phantomSegmentId = self.segmentationNode.GetSegmentation().AddEmptySegment("", "phantom")
    slicer.util.updateSegmentBinaryLabelmapFromArray(phantomArray, self.segmentationNode, self.phantomSegmentId, self.volumeNode)

    self.segmentEditorWidget = slicer.qMRMLSegmentEditorWidget()
    self.segmentEditorWidget.setMRMLScene(slicer.mrmlScene)
    self.segmentEditorNode = slicer.mrmlScene.AddNewNodeByClass("vtkMRMLSegmentEditorNode")
    # Allow the custom region segment to overlap with the phantom
    self.segmentEditorNode.SetOverwriteMode(slicer.vtkMRMLSegmentEditorNode.OverwriteNone)
    self.segmentEditorWidget.setMRMLSegmentEditorNode(self.segmentEditorNode)
    self.segmentEditorWidget.setSegmentationNode(self.segmentationNode)
    try:
      self.segmentEditorWidget.setSourceVolumeNode(self.volumeNode)
    except AttributeError:
      # Legacy (Slicer-5.0 and earlier)
      self.segmentEditorWidget.setMasterVolumeNode(self.volumeNode)
    self.segmentEditorWidget.setCurrentSegmentID(self.phantomSegmentId)

    self.segmentEditorWidget.setActiveEffectByName("Wrap Solidify")
    self.effect = self.segmentEditorWidget.activeEffect()
    self.assertIsNotNone(self.effect)

    self.phantomVolume = self._segmentVolume(self.phantomSegmentId)

  def _addSphereSegment(self, name, offset, radius):
    """Add a sphere-shaped segment, centered on the X axis of the phantom."""
    import numpy as np
    n = self.PHANTOM_SIZE
    c = n / 2.0
    z, y, x = np.indices((n, n, n))
    sphereArray = (((x - c - offset) ** 2 + (y - c) ** 2 + (z - c) ** 2) <= radius ** 2).astype(np.uint8)
    segmentId = self.segmentationNode.GetSegmentation().AddEmptySegment("", name)
    slicer.util.updateSegmentBinaryLabelmapFromArray(sphereArray, self.segmentationNode, segmentId, self.volumeNode)
    return segmentId

  def _segmentArray(self, segmentId):
    return slicer.util.arrayFromSegmentBinaryLabelmap(self.segmentationNode, segmentId, self.volumeNode) > 0

  def _segmentVolume(self, segmentId):
    """Get segment volume in mm3 (voxel size of the phantom is 1mm)."""
    return float(self._segmentArray(segmentId).sum())

  def _isSegmentVoxelSet(self, segmentId, offset):
    """Returns true if the voxel on the X axis of the phantom, at the given offset from the center, is in the segment."""
    c = int(self.PHANTOM_SIZE / 2)
    return bool(self._segmentArray(segmentId)[c, c, c + int(offset)])

  def _isAnySegmentVoxelSet(self, segmentId, offsetMin, offsetMax):
    """Returns true if any voxel on the X axis of the phantom, in the given offset range from the center, is in the segment."""
    c = int(self.PHANTOM_SIZE / 2)
    return bool(self._segmentArray(segmentId)[c, c, c + int(offsetMin):c + int(offsetMax) + 1].any())

  @staticmethod
  def _modelVolume(modelNode):
    massProperties = vtk.vtkMassProperties()
    massProperties.SetInputData(modelNode.GetPolyData())
    massProperties.Update()
    return massProperties.GetVolume()

  def _apply(self, **parameters):
    """Reset all effect parameters to default, set the specified parameters, and run the effect."""
    defaults = {
      "region": "outerSurface",
      "regionSegmentID": "",
      "carveHolesInOuterSurface": "False",
      "carveHolesInOuterSurfaceDiameter": 10.0,
      "splitCavities": "False",
      "splitCavitiesDiameter": 5.0,
      "createShell": "False",
      "shellThickness": 1.5,
      "shellOffsetDirection": "inside",
      "preserveCracks": "True",
      "outputType": "segment",
      "remeshOversampling": 1.5,
      "smoothingFactor": 0.2,
      "shrinkwrapIterations": 6,
      "saveIntermediateResults": "False",
      }
    for name, value in parameters.items():
      if name not in defaults:
        raise ValueError("Unknown parameter: " + name)
    defaults.update(parameters)
    for name, value in defaults.items():
      self.effect.setParameter(name, str(value) if isinstance(value, bool) else value)
    self.effect.self().onApply()

  def _assertVolume(self, actualVolume, expectedVolume, tolerancePercent, description):
    differencePercent = 100.0 * (actualVolume - expectedVolume) / expectedVolume
    logging.info("{0}: volume = {1:.0f} mm3, expected = {2:.0f} mm3, difference = {3:.1f}%".format(
      description, actualVolume, expectedVolume, differencePercent))
    self.assertLessEqual(abs(differencePercent), tolerancePercent,
      "{0}: volume {1:.0f} mm3 differs from the expected {2:.0f} mm3 by more than {3}%".format(
      description, actualVolume, expectedVolume, tolerancePercent))

  # ------------------------------------------------------------------
  # Tests

  def test_UserInterface(self):
    """Test that changing options in the GUI changes the effect parameters and enables/disables dependent widgets."""
    self.delayDisplay("Starting test_UserInterface")
    self._setUpPhantom("solid")
    effect = self.effect
    ui = effect.self().ui

    # Default state
    self.assertEqual(effect.parameter("region"), "outerSurface")
    self.assertEqual(effect.parameter("outputType"), "segment")
    self.assertEqual(effect.parameter("shellOffsetDirection"), "inside")
    self.assertTrue(ui.regionOuterSurfaceRadioButton.checked)
    self.assertTrue(ui.outputSegmentRadioButton.checked)
    self.assertTrue(ui.carveHolesInOuterSurfaceCheckBox.enabled)
    self.assertFalse(ui.carveHolesInOuterSurfaceDiameterSlider.enabled)
    self.assertFalse(ui.splitCavitiesCheckBox.enabled)
    self.assertFalse(ui.splitCavitiesDiameterSlider.enabled)
    self.assertFalse(ui.regionSegmentSelector.enabled)
    self.assertFalse(ui.shellThicknessSlider.enabled)

    # Region: outer surface options
    ui.carveHolesInOuterSurfaceCheckBox.click()
    self.assertEqual(effect.parameter("carveHolesInOuterSurface"), "True")
    self.assertTrue(ui.carveHolesInOuterSurfaceDiameterSlider.enabled)
    ui.carveHolesInOuterSurfaceDiameterSlider.value = 12.0
    self.assertEqual(effect.doubleParameter("carveHolesInOuterSurfaceDiameter"), 12.0)

    # Region: largest cavity
    ui.regionLargestCavityRadioButton.click()
    self.assertEqual(effect.parameter("region"), "largestCavity")
    self.assertTrue(ui.carveHolesInOuterSurfaceCheckBox.enabled)
    self.assertTrue(ui.splitCavitiesCheckBox.enabled)
    self.assertFalse(ui.splitCavitiesDiameterSlider.enabled)
    self.assertFalse(ui.regionSegmentSelector.enabled)
    ui.splitCavitiesCheckBox.click()
    self.assertEqual(effect.parameter("splitCavities"), "True")
    self.assertTrue(ui.splitCavitiesDiameterSlider.enabled)
    ui.splitCavitiesDiameterSlider.value = 18.0
    self.assertEqual(effect.doubleParameter("splitCavitiesDiameter"), 18.0)

    # Region: custom segment
    ui.regionSegmentRadioButton.click()
    self.assertEqual(effect.parameter("region"), "segment")
    self.assertFalse(ui.carveHolesInOuterSurfaceCheckBox.enabled)
    self.assertFalse(ui.carveHolesInOuterSurfaceDiameterSlider.enabled)
    self.assertFalse(ui.splitCavitiesCheckBox.enabled)
    self.assertFalse(ui.splitCavitiesDiameterSlider.enabled)
    self.assertTrue(ui.regionSegmentSelector.enabled)

    # Region: back to outer surface
    ui.regionOuterSurfaceRadioButton.click()
    self.assertEqual(effect.parameter("region"), "outerSurface")
    self.assertTrue(ui.carveHolesInOuterSurfaceCheckBox.enabled)
    self.assertFalse(ui.splitCavitiesCheckBox.enabled)

    # Create shell
    self.assertFalse(ui.shellOffsetInsideRadioButton.enabled)
    self.assertFalse(ui.shellOffsetOutsideRadioButton.enabled)
    self.assertFalse(ui.shellPreserveCracksCheckBox.enabled)
    ui.createShellCheckBox.click()
    self.assertEqual(effect.parameter("createShell"), "True")
    self.assertTrue(ui.shellThicknessSlider.enabled)
    self.assertTrue(ui.shellOffsetInsideRadioButton.enabled)
    self.assertTrue(ui.shellOffsetOutsideRadioButton.enabled)
    self.assertTrue(ui.shellPreserveCracksCheckBox.enabled)
    ui.shellOffsetOutsideRadioButton.click()
    self.assertEqual(effect.parameter("shellOffsetDirection"), "outside")
    ui.shellOffsetInsideRadioButton.click()
    self.assertEqual(effect.parameter("shellOffsetDirection"), "inside")
    ui.shellPreserveCracksCheckBox.click()
    self.assertEqual(effect.parameter("preserveCracks"), "False")
    ui.shellThicknessSlider.value = 3.0
    self.assertEqual(effect.doubleParameter("shellThickness"), 3.0)

    # Output type
    ui.outputNewSegmentRadioButton.click()
    self.assertEqual(effect.parameter("outputType"), "newSegment")
    ui.outputModelRadioButton.click()
    self.assertEqual(effect.parameter("outputType"), "model")
    ui.outputSegmentRadioButton.click()
    self.assertEqual(effect.parameter("outputType"), "segment")

    # Advanced options (widgets in the section are disabled while the section is collapsed)
    ui.advancedSettingsFrame.collapsed = False
    ui.smoothingFactorSlider.value = 0.5
    self.assertEqual(effect.doubleParameter("smoothingFactor"), 0.5)
    ui.remeshOversamplingSlider.value = 2.0
    self.assertEqual(effect.doubleParameter("remeshOversampling"), 2.0)
    ui.iterationsSlider.value = 8
    self.assertEqual(effect.integerParameter("shrinkwrapIterations"), 8)
    ui.saveIntermediateResultsCheckBox.click()
    self.assertEqual(effect.parameter("saveIntermediateResults"), "True")

    # Parameter changes are reflected in the GUI
    effect.setParameter("region", "largestCavity")
    self.assertTrue(ui.regionLargestCavityRadioButton.checked)
    self.assertTrue(ui.splitCavitiesCheckBox.enabled)
    effect.setParameter("outputType", "newSegment")
    self.assertTrue(ui.outputNewSegmentRadioButton.checked)
    effect.setParameter("shellOffsetDirection", "outside")
    self.assertTrue(ui.shellOffsetOutsideRadioButton.checked)

    self.delayDisplay("test_UserInterface passed")

  def test_RegionOuterSurface(self):
    """Outer surface: internal cavities are filled."""
    self.delayDisplay("Starting test_RegionOuterSurface")
    self._setUpPhantom("cavities")
    solidVolume = self._sphereVolume(self.BODY_RADIUS)
    # Make sure that the phantom has cavities
    self.assertLess(self.phantomVolume, solidVolume * 0.92)

    self._apply(region="outerSurface")

    self.assertEqual(self.segmentationNode.GetSegmentation().GetNumberOfSegments(), 1)
    self._assertVolume(self._segmentVolume(self.phantomSegmentId), solidVolume, 3, "Outer surface")
    # Center of the cavities are filled
    self.assertTrue(self._isSegmentVoxelSet(self.phantomSegmentId, self.MAIN_CAVITY_OFFSET))
    self.assertTrue(self._isSegmentVoxelSet(self.phantomSegmentId, self.SIDE_CAVITY_OFFSET))
    self.delayDisplay("test_RegionOuterSurface passed")

  def test_RegionOuterSurfaceCarveHoles(self):
    """Outer surface with carve holes: cavities are filled only if their opening is smaller than the specified diameter."""
    self.delayDisplay("Starting test_RegionOuterSurfaceCarveHoles")
    solidVolume = self._sphereVolume(self.BODY_RADIUS)
    openingDiameter = 2 * self.CUP_OPENING_RADIUS

    # Opening is smaller than the specified diameter: cavity is filled
    self._setUpPhantom("cup")
    self._apply(region="outerSurface", carveHolesInOuterSurface=True, carveHolesInOuterSurfaceDiameter=openingDiameter * 2.0)
    self._assertVolume(self._segmentVolume(self.phantomSegmentId), solidVolume, 3, "Carve holes, large diameter")
    self.assertTrue(self._isSegmentVoxelSet(self.phantomSegmentId, self.CUP_CAVITY_OFFSET))

    # Opening is larger than the specified diameter: cavity is preserved
    self.setUp()
    self._setUpPhantom("cup")
    self._apply(region="outerSurface", carveHolesInOuterSurface=True, carveHolesInOuterSurfaceDiameter=openingDiameter * 0.5)
    self._assertVolume(self._segmentVolume(self.phantomSegmentId), self.phantomVolume, 3, "Carve holes, small diameter")
    self.assertFalse(self._isSegmentVoxelSet(self.phantomSegmentId, self.CUP_CAVITY_OFFSET))

    self.delayDisplay("test_RegionOuterSurfaceCarveHoles passed")

  def test_RegionLargestCavity(self):
    """Largest cavity: all the connected cavities are returned."""
    self.delayDisplay("Starting test_RegionLargestCavity")
    self._setUpPhantom("cavities")
    allCavitiesVolume = self._sphereVolume(self.BODY_RADIUS) - self.phantomVolume

    self._apply(region="largestCavity")

    self.assertEqual(self.segmentationNode.GetSegmentation().GetNumberOfSegments(), 1)
    self._assertVolume(self._segmentVolume(self.phantomSegmentId), allCavitiesVolume, 6, "Largest cavity")
    self.assertTrue(self._isSegmentVoxelSet(self.phantomSegmentId, self.MAIN_CAVITY_OFFSET))
    self.assertTrue(self._isSegmentVoxelSet(self.phantomSegmentId, self.SIDE_CAVITY_OFFSET))
    # Wall of the phantom is not part of the cavity
    self.assertFalse(self._isSegmentVoxelSet(self.phantomSegmentId, self.BODY_RADIUS - 2))
    self.delayDisplay("test_RegionLargestCavity passed")

  def test_RegionLargestCavitySplitCavities(self):
    """Largest cavity with split cavities: cavity that is connected to the main cavity
    by an opening that is smaller than the specified diameter is ignored."""
    self.delayDisplay("Starting test_RegionLargestCavitySplitCavities")
    mainCavityVolume = self._sphereVolume(self.MAIN_CAVITY_RADIUS)
    channelDiameter = 2 * self.CHANNEL_RADIUS

    # Connection is smaller than the specified diameter: only the main cavity is returned
    self._setUpPhantom("cavities")
    allCavitiesVolume = self._sphereVolume(self.BODY_RADIUS) - self.phantomVolume
    self._apply(region="largestCavity", splitCavities=True, splitCavitiesDiameter=channelDiameter * 2.0)
    self._assertVolume(self._segmentVolume(self.phantomSegmentId), mainCavityVolume, 6, "Split cavities, large diameter")
    self.assertTrue(self._isSegmentVoxelSet(self.phantomSegmentId, self.MAIN_CAVITY_OFFSET))
    self.assertFalse(self._isSegmentVoxelSet(self.phantomSegmentId, self.SIDE_CAVITY_OFFSET))

    # Connection is larger than the specified diameter: all cavities are returned
    self.setUp()
    self._setUpPhantom("cavities")
    self._apply(region="largestCavity", splitCavities=True, splitCavitiesDiameter=channelDiameter * 0.4)
    self._assertVolume(self._segmentVolume(self.phantomSegmentId), allCavitiesVolume, 6, "Split cavities, small diameter")
    self.assertTrue(self._isSegmentVoxelSet(self.phantomSegmentId, self.MAIN_CAVITY_OFFSET))
    self.assertTrue(self._isSegmentVoxelSet(self.phantomSegmentId, self.SIDE_CAVITY_OFFSET))

    self.delayDisplay("test_RegionLargestCavitySplitCavities passed")

  def test_RegionCustomSegment(self):
    """Custom region: the region segment is snapped to the surface of the selected segment."""
    self.delayDisplay("Starting test_RegionCustomSegment")
    self._setUpPhantom("cavities")
    mainCavityVolume = self._sphereVolume(self.MAIN_CAVITY_RADIUS)
    seedSegmentId = self._addSphereSegment("seed", self.MAIN_CAVITY_OFFSET, self.MAIN_CAVITY_RADIUS * 0.6)
    self.assertLess(self._segmentVolume(seedSegmentId), mainCavityVolume * 0.3)
    self.segmentEditorWidget.setCurrentSegmentID(self.phantomSegmentId)

    self._apply(region="segment", regionSegmentID=seedSegmentId)

    # The region segment is modified, the selected segment is unchanged
    self.assertEqual(self.segmentationNode.GetSegmentation().GetNumberOfSegments(), 2)
    self.assertEqual(self._segmentVolume(self.phantomSegmentId), self.phantomVolume)
    self._assertVolume(self._segmentVolume(seedSegmentId), mainCavityVolume, 6, "Custom region")
    self.assertFalse(self._isSegmentVoxelSet(seedSegmentId, self.SIDE_CAVITY_OFFSET))
    self.delayDisplay("test_RegionCustomSegment passed")

  def test_CreateShell(self):
    """Create shell: output is a shell of the specified thickness, inside or outside the extracted surface."""
    self.delayDisplay("Starting test_CreateShell")
    shellThickness = 3.0

    self._setUpPhantom("cavities")
    self._apply(region="outerSurface", createShell=True, shellThickness=shellThickness,
      shellOffsetDirection="inside", preserveCracks=False)
    insideShellVolume = self._segmentVolume(self.phantomSegmentId)
    self._assertVolume(insideShellVolume,
      self._sphereVolume(self.BODY_RADIUS) - self._sphereVolume(self.BODY_RADIUS - shellThickness), 10, "Shell inside")
    # Center of the phantom is empty, surface of the phantom is in the shell, voxel outside the phantom is empty
    self.assertFalse(self._isSegmentVoxelSet(self.phantomSegmentId, 0))
    self.assertTrue(self._isSegmentVoxelSet(self.phantomSegmentId, self.BODY_RADIUS - 1.5))
    self.assertFalse(self._isSegmentVoxelSet(self.phantomSegmentId, self.BODY_RADIUS + 1.5))

    self.setUp()
    self._setUpPhantom("cavities")
    self._apply(region="outerSurface", createShell=True, shellThickness=shellThickness,
      shellOffsetDirection="outside", preserveCracks=False)
    outsideShellVolume = self._segmentVolume(self.phantomSegmentId)
    self._assertVolume(outsideShellVolume,
      self._sphereVolume(self.BODY_RADIUS + shellThickness) - self._sphereVolume(self.BODY_RADIUS), 10, "Shell outside")
    self.assertFalse(self._isSegmentVoxelSet(self.phantomSegmentId, 0))
    self.assertFalse(self._isSegmentVoxelSet(self.phantomSegmentId, self.BODY_RADIUS - 1.5))
    self.assertTrue(self._isSegmentVoxelSet(self.phantomSegmentId, self.BODY_RADIUS + 1.5))

    self.assertGreater(outsideShellVolume, insideShellVolume)
    self.delayDisplay("test_CreateShell passed")

  def test_CreateShellPreserveCracks(self):
    """Create shell with preserve cracks: openings of the input segment are kept open in the shell."""
    self.delayDisplay("Starting test_CreateShellPreserveCracks")
    shellThickness = 3.0
    # The X axis of the phantom goes through the middle of the opening (on the negative side)
    # and through the intact wall of the phantom (on the positive side).

    self._setUpPhantom("cup")
    self._apply(region="outerSurface", createShell=True, shellThickness=shellThickness,
      shellOffsetDirection="inside", preserveCracks=False)
    closedShellVolume = self._segmentVolume(self.phantomSegmentId)
    self.assertTrue(self._isAnySegmentVoxelSet(self.phantomSegmentId, -self.PHANTOM_SIZE / 2, 0))
    self.assertTrue(self._isAnySegmentVoxelSet(self.phantomSegmentId, 0, self.PHANTOM_SIZE / 2 - 1))

    self.setUp()
    self._setUpPhantom("cup")
    self._apply(region="outerSurface", createShell=True, shellThickness=shellThickness,
      shellOffsetDirection="inside", preserveCracks=True)
    crackedShellVolume = self._segmentVolume(self.phantomSegmentId)
    self.assertFalse(self._isAnySegmentVoxelSet(self.phantomSegmentId, -self.PHANTOM_SIZE / 2, 0))
    self.assertTrue(self._isAnySegmentVoxelSet(self.phantomSegmentId, 0, self.PHANTOM_SIZE / 2 - 1))

    logging.info("Shell volume: closed = {0:.0f} mm3, cracks preserved = {1:.0f} mm3".format(closedShellVolume, crackedShellVolume))
    self.assertLess(crackedShellVolume, closedShellVolume)
    self.assertGreater(crackedShellVolume, closedShellVolume * 0.95)
    self.delayDisplay("test_CreateShellPreserveCracks passed")

  def test_OutputTypes(self):
    """Output can be written to the selected segment, to a new segment, or to a model node."""
    self.delayDisplay("Starting test_OutputTypes")
    self._setUpPhantom("cavities")
    segmentation = self.segmentationNode.GetSegmentation()
    solidVolume = self._sphereVolume(self.BODY_RADIUS)
    numberOfModels = slicer.mrmlScene.GetNumberOfNodesByClass("vtkMRMLModelNode")

    # New segment: selected segment is unchanged
    self._apply(region="outerSurface", outputType="newSegment")
    self.assertEqual(segmentation.GetNumberOfSegments(), 2)
    self.assertEqual(self._segmentVolume(self.phantomSegmentId), self.phantomVolume)
    newSegmentId = segmentation.GetSegmentIdBySegmentName("phantom_solid")
    self.assertTrue(newSegmentId)
    self._assertVolume(self._segmentVolume(newSegmentId), solidVolume, 3, "Output new segment")
    self.assertEqual(slicer.mrmlScene.GetNumberOfNodesByClass("vtkMRMLModelNode"), numberOfModels)

    # Model: segmentation is unchanged
    self.segmentEditorWidget.setCurrentSegmentID(self.phantomSegmentId)
    self._apply(region="outerSurface", outputType="model")
    self.assertEqual(segmentation.GetNumberOfSegments(), 2)
    self.assertEqual(self._segmentVolume(self.phantomSegmentId), self.phantomVolume)
    self.assertEqual(slicer.mrmlScene.GetNumberOfNodesByClass("vtkMRMLModelNode"), numberOfModels + 1)
    outputModelNode = self.segmentEditorNode.GetNodeReference("WrapSolidify.OutputModelNodeID")
    self.assertIsNotNone(outputModelNode)
    self.assertEqual(outputModelNode.GetName(), "phantom")
    self._assertVolume(self._modelVolume(outputModelNode), solidVolume, 3, "Output model")

    # Model: the same model node is reused when the effect is applied again
    self._apply(region="largestCavity", outputType="model")
    self.assertEqual(slicer.mrmlScene.GetNumberOfNodesByClass("vtkMRMLModelNode"), numberOfModels + 1)
    self.assertEqual(self.segmentEditorNode.GetNodeReference("WrapSolidify.OutputModelNodeID"), outputModelNode)
    self._assertVolume(self._modelVolume(outputModelNode), solidVolume - self.phantomVolume, 6, "Output model, reused")

    # Segment: selected segment is overwritten
    self._apply(region="outerSurface", outputType="segment")
    self.assertEqual(segmentation.GetNumberOfSegments(), 2)
    self._assertVolume(self._segmentVolume(self.phantomSegmentId), solidVolume, 3, "Output segment")
    self.assertEqual(slicer.mrmlScene.GetNumberOfNodesByClass("vtkMRMLModelNode"), numberOfModels + 1)

    self.delayDisplay("test_OutputTypes passed")
