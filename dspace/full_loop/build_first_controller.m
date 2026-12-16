function build_first_controller(configFile)
% Build the reference SIC for an initial ConfigurationDesk project.
repo = fileparts(fileparts(fileparts(mfilename('fullpath'))));
workspace = fileparts(repo);
if nargin < 1 || isempty(configFile)
    configFile = fullfile(repo, 'config', 'lab.local.json');
    if ~isfile(configFile), configFile = fullfile(repo, 'config', 'lab.example.json'); end
end
config = jsondecode(fileread(configFile));
setenv('CAVS_CONTROLLER_MODEL', fullfile(workspace, 'scalexio_path_demo.slx'));
setenv('CAVS_WORKSPACE', workspace);
setenv('CAVS_WSL_USER', config.wsl_user);
setenv('CAVS_TARGET_HOST_ADDRESS', config.scalexio_host_address);
setenv('CAVS_WSL_BRIDGE_WORKSPACE', config.wsl_bridge_workspace);
run(fullfile(repo, 'src', 'gui_visualizer', 'gui_visualizer', 'build_controller.m'));
end
