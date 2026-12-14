function deploy_ros_bridge(configFile)
%DEPLOY_ROS_BRIDGE Generate the interface and build the ROS nodes in WSL.
project = fileparts(mfilename('fullpath'));
repo = fileparts(fileparts(project));
if nargin < 1 || isempty(configFile)
    configFile = fullfile(repo, 'config', 'lab.local.json');
    if ~isfile(configFile), configFile = fullfile(repo, 'config', 'lab.example.json'); end
end
config = jsondecode(fileread(configFile));
previous = cd(project);
restoreFolder = onCleanup(@() cd(previous));
model = 'scalexio_ros';
open_system(fullfile(project, [model '.slx']));
% The vendor updater resolves bus objects in the base workspace. Model
% callbacks invoked from this function can load them into its local workspace.
busData = load(fullfile(project, 'scalexio_bus.mat'), 'Point');
assignin('base', 'Point', busData.Point);
setup = find_system(model, 'SearchDepth', 1, 'MaskType', 'dsa_ROS_Setup_Interface');
setup = setup{1};
assert(strcmp(get_param(setup, 'export'), 'on'), ...
    'Enable automatic remote deployment in Setup_ROS_Interface.');
values = get_param(setup, 'MaskValues');
assert(numel(values) >= 6 && strcmp(values{1}, 'jazzy') && ...
    strcmp(values{3}, config.wsl_user) && strcmp(values{4}, config.scalexio_host_address) && ...
    strcmp(values{6}, config.wsl_bridge_workspace), ...
    'Update the echo model Setup ROS Interface block to match lab.local.json.');
assert(~isempty(regexp(config.wsl_distribution, '^[A-Za-z0-9_.-]+$', 'once')) && ...
    ~isempty(regexp(config.wsl_user, '^[A-Za-z0-9_.-]+$', 'once')), ...
    'Invalid WSL distribution or user name.');
[status, output] = system(sprintf('wsl.exe -d %s -u %s -- test -r /opt/ros/jazzy/setup.bash', ...
    config.wsl_distribution, config.wsl_user));
assert(status == 0, 'Unable to start ROS Jazzy in WSL. %s', output);

% The vendor SSH client reads a literal password from the setup mask.
% Keep it in memory only for the duration of this invocation.
passwordField = javax.swing.JPasswordField(24);
panel = javax.swing.JPanel();
panel.add(javax.swing.JLabel(['WSL SSH password for ' config.wsl_user]));
panel.add(passwordField);
pane = javax.swing.JOptionPane(panel, javax.swing.JOptionPane.QUESTION_MESSAGE, ...
    javax.swing.JOptionPane.OK_CANCEL_OPTION);
dialog = pane.createDialog('Deploy SCALEXIO ROS bridge');
dialog.setAlwaysOnTop(true);
dialog.setVisible(true);
dialog.dispose();
choice = pane.getValue();
if isempty(choice) || ~isnumeric(choice) || choice ~= 0
    error('Deployment canceled.');
end
password = char(passwordField.getPassword())';
password = reshape(password, 1, []);
passwordField.setText('');
assert(~isempty(password), 'An SSH password is required.');
set_param(setup, 'password', password);
clear password
forgetPassword = onCleanup(@() set_param(setup, 'password', ''));
open_system([model '/Update_ROS_Interface']);
clear forgetPassword
assert(isempty(get_param(setup, 'password')));
save_system(model);
end
