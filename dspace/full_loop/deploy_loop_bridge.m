function deploy_loop_bridge(configFile)
% Generate the ROS interface beside the workspace model and deploy it to WSL.
repo = fileparts(fileparts(fileparts(mfilename('fullpath'))));
workspace = fileparts(repo);
if nargin < 1 || isempty(configFile)
    configFile = fullfile(repo, 'config', 'lab.local.json');
    if ~isfile(configFile), configFile = fullfile(repo, 'config', 'lab.example.json'); end
end
config = jsondecode(fileread(configFile));
previous = cd(workspace);
restoreFolder = onCleanup(@() cd(previous));
model = 'scalexio_path_demo';
open_system(fullfile(workspace, [model '.slx']));
busData = load(fullfile(workspace, 'scalexio_bus.mat'), 'Point');
assignin('base', 'Point', busData.Point);
blocks = find_system(model, 'SearchDepth', 1, 'MaskType', 'dsa_ROS_Setup_Interface');
assert(isscalar(blocks), 'Expected one Setup ROS Interface block.');
setup = blocks{1};
values = get_param(setup, 'MaskValues');
assert(numel(values) >= 6 && strcmp(values{1}, 'jazzy') && strcmp(values{2}, 'on') && ...
    strcmp(values{3}, config.wsl_user) && strcmp(values{4}, config.scalexio_host_address) && ...
    strcmp(values{6}, config.wsl_bridge_workspace), ...
    ['Setup ROS Interface does not match lab configuration. Update its WSL user, ', ...
     'host address and destination in Simulink before deploying.']);
field = javax.swing.JPasswordField(24);
panel = javax.swing.JPanel();
panel.add(javax.swing.JLabel(['WSL SSH password for ' config.wsl_user]));
panel.add(field);
pane = javax.swing.JOptionPane(panel, javax.swing.JOptionPane.QUESTION_MESSAGE, ...
    javax.swing.JOptionPane.OK_CANCEL_OPTION);
dialog = pane.createDialog('Deploy SCALEXIO ROS bridge');
dialog.setAlwaysOnTop(true);
dialog.setVisible(true);
dialog.dispose();
choice = pane.getValue();
if isempty(choice) || ~isnumeric(choice) || choice ~= 0, error('Deployment canceled.'); end
password = reshape(char(field.getPassword())', 1, []);
field.setText('');
assert(~isempty(password), 'An SSH password is required.');
set_param(setup, 'password', password);
clear password
forgetPassword = onCleanup(@() set_param(setup, 'password', ''));
open_system([model '/Update_ROS_Interface']);
clear forgetPassword
assert(isempty(get_param(setup, 'password')));
save_system(model);
end
