# SCALEXIO demo assets

These are credential-cleared copies of the models and scripts used on the
December 2026 lab setup. The live working files are in the parent workspace;
the application deployed on the SCALEXIO is not changed by these copies.
For first-time setup, including generating the bridge and the initial SIC,
follow [START_HERE.md](../START_HERE.md).

- `round_trip/` contains the Point echo model, bus definition, Windows
  publisher, WSL autodeployment helper and [round-trip guide](round_trip/ROUND_TRIP_TEST.md).
  The echo model and loop controller have different application behavior; the
  currently deployed loop controller does not echo the sample Points.
- `full_loop/` contains the reference loop controller and its bus definition.
  The [loop demo guide](../docs/LOOPED_PATH_DEMO_GUIDE.md) describes the installed
  workspace and the GUI workflow.

The GUI builds the selected model in its own folder and expects
`scalexio_bus.mat` beside it. To use the reference copies, first stop and
disarm the car, back up any existing files, and copy both files from
`full_loop/` to a working folder. Select that model in the GUI, then build
and load it. The GUI also expects a matching generated WSL ROS bridge and
ConfigurationDesk project.

The setup block password fields in both repository models are empty. Supply
the WSL password locally when updating the ROS interface using the dSPACE
autodeployment helper; do not save credentials in a model or commit them.
Both sanitized models generated SIC files in a temporary build directory using
the lab's existing generated ROS interface files. A build without those files
failed; generate them through the ROS interface update/autodeployment before
building on a fresh setup. The sanitized copies have not been downloaded or
driven independently. Replacing the echo and loop applications requires a
ConfigurationDesk build and download each time.
