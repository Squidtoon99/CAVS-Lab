% Build a controller that uses the existing SCALEXIO ROS bridge interface.
modelFile = getenv('CAVS_CONTROLLER_MODEL');
workspace = getenv('CAVS_WORKSPACE');
assert(isfile(modelFile), 'Selected model does not exist.');
setenv('CommonProgramFiles', 'C:\Program Files\Common Files');
run('C:\Program Files\dSPACE RCPHIL 2025-B\MATLAB\RCPHIL\Config\rcphil_env_prestartup.m');
run('C:\Program Files\Common Files\dSPACE\MATLAB Integration Base\Integration Files\dspacerc.m');
cd(workspace);
busData = load(fullfile(workspace, 'scalexio_bus.mat'), 'Point');
assignin('base', 'Point', busData.Point);
[folder, name] = fileparts(modelFile);
addpath(folder);
referenceFile = fullfile(workspace, 'scalexio_path_demo.slx');
if strcmpi(name, 'scalexio_path_demo')
    assert(strcmpi(modelFile, referenceFile), ...
        'A model with the reference name must be the workspace reference file.');
end
load_system(referenceFile);
load_system(modelFile);
assert(strcmp(get_param(name, 'SystemTargetFile'), 'dsrt.tlc') || ...
       contains(lower(get_param(name, 'SystemTargetFile')), 'rti'), ...
       'The selected model must use a dSPACE real-time target.');
required = {'Setup_ROS_Interface','Receive/DataReceive','Transmit/Data Transmit','Transmit/DataGenerator'};
for i = 1:numel(required)
    assert(getSimulinkBlockHandle([name '/' required{i}]) > 0, ...
        'Model is missing required PiRacer controller interface block: %s', required{i});
end
setup = get_param([name '/Setup_ROS_Interface'], 'MaskValues');
assert(numel(setup) >= 6 && strcmp(setup{1},'jazzy') && ...
    strcmp(setup{2},'on') && strcmp(setup{3},getenv('CAVS_WSL_USER')) && ...
    strcmp(setup{4},getenv('CAVS_TARGET_HOST_ADDRESS')) && strcmp(setup{6},getenv('CAVS_WSL_BRIDGE_WORKSPACE')), ...
    'Model ROS setup does not match the existing WSL bridge. Update its ROS interface first.');
for suffix = {'Receive/DataReceive', 'Transmit/Data Transmit'}
    candidate = [name '/' suffix{1}];
    reference = ['scalexio_path_demo/' suffix{1}];
    assert(strcmp(get_param(candidate,'ReferenceBlock'),get_param(reference,'ReferenceBlock')) && ...
        isequal(get_param(candidate,'MaskValues'),get_param(reference,'MaskValues')), ...
        'Controller transport blocks must match the deployed ROS bridge.');
end
slbuild(name);
sic = fullfile(workspace, [name '.sic']);
assert(isfile(sic), 'The dSPACE build did not produce the expected SIC file.');
fprintf('CAVS_SIC=%s\n', sic);
