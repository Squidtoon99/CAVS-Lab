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
checkPorts([name '/Receive/DataReceive'], 'dsmpblib/Data Inport', ...
    {'Data','Received Bytes','Status','Source IP Address','Source Port'}, ...
    {'uint8','uint32','uint32','uint8','uint32'}, [1024,1,1,4,1]);
checkPorts([name '/Transmit/Data Transmit'], 'dsmpblib/Data Outport', ...
    {'Data','Bytes to Send'}, {'uint8','uint32'}, [40,1]);
slbuild(name);
sic = fullfile(workspace, [name '.sic']);
assert(isfile(sic), 'The dSPACE build did not produce the expected SIC file.');
fprintf('CAVS_SIC=%s\n', sic);

function checkPorts(block, libraryBlock, names, types, widths)
% Check the real MIPS signal definitions, not the empty block mask values.
assert(strcmp(get_param(block, 'ReferenceBlock'), libraryBlock), ...
    'Controller block %s must use %s.', block, libraryBlock);
data = get_param(block, 'UserData');
assert(isstruct(data) && isfield(data, 'BlkData') && isfield(data.BlkData, 'Ports'), ...
    'Controller block %s has no signal definitions.', block);
ports = data.BlkData.Ports;
assert(numel(ports) == numel(names), 'Wrong number of signals in %s.', block);
for i = 1:numel(names)
    assert(strcmp(ports(i).Name, names{i}) && strcmp(ports(i).DataType, types{i}) && ...
        str2double(ports(i).Width) == widths(i), ...
        'Signal %d in %s must be %s, %s[%d].', i, block, names{i}, types{i}, widths(i));
end
end
