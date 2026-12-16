% Offline behavioral check of the exact controller function used by the chart.
clear cavs_track_controller
dt = 0.001;
x = 400; y = 70; heading = pi; counter = 0;
seen_dwell = false; dwell_samples = 0; reached_end = false; stopped_in_dwell = true;
max_steer = 0; path = zeros(90000, 3);
for k = 1:90000
    if mod(k, 50) == 1
        counter = mod(counter+1, 256);
    end
    [throttle, steering, status] = cavs_track_controller(x, y, heading, 1, counter);
    max_steer = max(max_steer, abs(steering));
    path(k,:) = [x y status];
    if status == 2
        seen_dwell = true;
        dwell_samples = dwell_samples + 1;
        stopped_in_dwell = stopped_in_dwell && throttle == 0;
    elseif status == 3
        reached_end = true;
        path = path(1:k,:);
        break
    elseif status == 4
        error('Controller fault at t=%.2f, x=%.1f, y=%.1f, heading=%.2f', k*dt, x, y, heading);
    end
    speed = 300 * throttle;  % illustrative 60 px/s at throttle 0.2
    x = x + speed*cos(heading)*dt;
    y = y + speed*sin(heading)*dt;
    heading = heading - speed/35*tan(0.5*steering)*dt;
end
assert(seen_dwell && dwell_samples >= 2000 && stopped_in_dwell && reached_end && max_steer <= 0.8);
lap_time = k * dt;
clear cavs_track_controller
[t, s, code] = cavs_track_controller(400,70,0,1,1);
assert(code == 4 && t == 0 && s == 0, 'Incorrect initial heading must fault');
clear cavs_track_controller
for k = 1:402
    [t, s, code] = cavs_track_controller(400,70,pi,1,1);
end
assert(code == 4 && t == 0 && s == 0, 'A stale position counter must fault');
[t, s, code] = cavs_track_controller(400,70,pi,0,1);
assert(code == 0 && t == 0 && s == 0, 'Disarm must reset the controller');
fprintf('PASS: simulated loop and stationary intersection dwell, %.1f s, max steering %.3f\n', lap_time, max_steer);
