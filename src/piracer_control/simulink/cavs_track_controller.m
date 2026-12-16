function [throttle, steering, status] = cavs_track_controller(x, y, heading, run, counter)
% Image-plane waypoint demo controller. One call per 1 ms model step.
% Status: 0 disarmed, 1 driving, 2 intersection dwell, 3 complete, 4 fault.
% Inputs are pixels and radians in camera_image_pixels, not calibrated metres.
%#codegen
persistent phase waypoint stopped dwell_ticks last_counter stale_ticks run_ticks
if isempty(phase)
    phase = 0; waypoint = 2; stopped = false; dwell_ticks = 0;
    last_counter = -1; stale_ticks = 0; run_ticks = 0;
end
throttle = 0; steering = 0; status = 0;
if run < 0.5
    phase = 0; waypoint = 2; stopped = false; dwell_ticks = 0;
    last_counter = counter; stale_ticks = 0; run_ticks = 0;
    return
end
if ~isfinite(x) || ~isfinite(y) || ~isfinite(heading) || ~isfinite(counter)
    phase = 4;
end
if counter ~= last_counter
    last_counter = counter; stale_ticks = 0;
else
    stale_ticks = stale_ticks + 1;
end
run_ticks = run_ticks + 1;
if stale_ticks > 400 || run_ticks > 90000 || x < 100 || x > 710 || y < 35 || y > 780
    phase = 4;
end
% Proposed route on the 816 x 818 preview. Requires physical validation.
wx = [400 300 240 190 160 150 150 155 165 185 215 250 290 350 420 490 560 600 625 645 660 665 650 610 550 400];
wy = [70 70 78 108 155 220 300 330 350 365 375 375 375 375 375 375 375 375 355 325 300 220 140 90 70 70];
if phase == 0
    % Select the nearest directed route segment; heading breaks ties at
    % shared waypoints. Do not join from outside the guarded corridor or
    % when the vehicle faces against the selected segment.
    best_distance = Inf; best_heading_error = Inf; best_segment = 1;
    for j = 1:25
        dx = wx(j+1)-wx(j); dy = wy(j+1)-wy(j);
        u = max(0, min(1, ((x-wx(j))*dx+(y-wy(j))*dy)/(dx*dx+dy*dy)));
        distance_to_segment = hypot(x-(wx(j)+u*dx), y-(wy(j)+u*dy));
        heading_error = abs(atan2(sin(heading-atan2(dy,dx)), cos(heading-atan2(dy,dx))));
        if distance_to_segment < best_distance - 1e-9 || ...
                (abs(distance_to_segment-best_distance) <= 1e-9 && heading_error < best_heading_error)
            best_distance = distance_to_segment; best_heading_error = heading_error; best_segment = j;
        end
    end
    % The finish and start share an endpoint. After lap reset, a car just
    % short of that endpoint is geometrically nearer the final segment;
    % reselecting it immediately reports another completed lap. Treat the
    % adapter's start/reset area as the beginning of the next traversal.
    if best_segment == 25 && hypot(x-wx(1), y-wy(1)) <= 30 && ...
            abs(atan2(sin(heading-pi), cos(heading-pi))) <= 0.5
        best_segment = 1;
    end
    if best_distance > 40 || best_heading_error > 0.9
        phase = 4;
    else
        waypoint = best_segment + 1;
        stopped = best_segment >= 13;
        phase = 1;
    end
end
if phase == 2
    dwell_ticks = dwell_ticks + 1;
    if dwell_ticks >= 2000
        phase = 1; stopped = true; waypoint = 14;
    end
    status = 2;
    return
end
if phase == 3 || phase == 4
    status = phase;
    return
end
% Advance only when close to the current waypoint; the stop and final point
% are never skipped. Off-route detection limits the current segment error.
for k = 1:26
    if waypoint >= 26 || (waypoint == 13 && ~stopped)
        break
    end
    px = wx(waypoint)-wx(waypoint-1); py = wy(waypoint)-wy(waypoint-1);
    along = ((x-wx(waypoint-1))*px + (y-wy(waypoint-1))*py)/(px*px+py*py);
    lateral = abs((x-wx(waypoint-1))*py - (y-wy(waypoint-1))*px)/sqrt(px*px+py*py);
    if hypot(x-wx(waypoint), y-wy(waypoint)) < 35 || (along >= 1 && lateral < 35)
        waypoint = waypoint + 1;
    else
        break
    end
end
ax = wx(waypoint-1); ay = wy(waypoint-1);
bx = wx(waypoint); by = wy(waypoint);
vx = bx-ax; vy = by-ay;
u = max(0, min(1, ((x-ax)*vx+(y-ay)*vy)/(vx*vx+vy*vy)));
if hypot(x-(ax+u*vx), y-(ay+u*vy)) > 65
    phase = 4; status = 4; return
end
distance = hypot(x-wx(waypoint), y-wy(waypoint));
along_target = ((x-bx)*vx + (y-by)*vy) / sqrt(vx*vx+vy*vy);
if waypoint == 13 && ~stopped && (distance < 30 || along_target >= -25)
    phase = 2; dwell_ticks = 0; status = 2; return
end
if waypoint == 26 && (distance < 25 || along_target >= -20)
    phase = 3; status = 3; return
end
% Aim ahead along the route so the vehicle starts turning before a corner.
% Do not look beyond a mandatory stop or the end of the route.
lookahead = 90;
tx = ax + u*vx; ty = ay + u*vy;
last_target = 26;
if ~stopped
    last_target = 13;
end
for j = waypoint:26
    dx = wx(j)-tx; dy = wy(j)-ty;
    length_to_end = hypot(dx, dy);
    if length_to_end >= lookahead && length_to_end > 0
        tx = tx + lookahead*dx/length_to_end;
        ty = ty + lookahead*dy/length_to_end;
        break
    end
    tx = wx(j); ty = wy(j);
    lookahead = lookahead - length_to_end;
    if j >= last_target
        break
    end
end
distance_to_target = hypot(tx-x, ty-y);
angle_error = atan2(sin(atan2(ty-y, tx-x)-heading), ...
                    cos(atan2(ty-y, tx-x)-heading));
% 35 pixels approximates the PiRacer wheelbase at the tag plane. Steering
% direction follows the measured PiRacer convention: positive is right.
wheel_angle = atan2(120*sin(angle_error), max(35, distance_to_target));
steering = max(-0.8, min(0.8, -wheel_angle/0.5));
throttle = 0.20;
status = 1;
end
