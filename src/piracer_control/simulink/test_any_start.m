% Exercise each directed route segment and the next intersection/end stop.
route = [400 70;300 70;240 78;190 108;160 155;150 220;150 300;155 330;165 350;185 365;215 375;250 375;290 375;350 375;420 375;490 375;560 375;600 375;625 355;645 325;660 300;665 220;650 140;610 90;550 70;400 70];
for startSegment = 1:25
    clear cavs_track_controller
    a = route(startSegment,:); b = route(startSegment+1,:);
    v = b-a; heading = atan2(v(2),v(1)); point = (a+b)/2; counter = 1;
    [~,~,status] = cavs_track_controller(point(1),point(2),heading,1,counter);
    assert(status == 1 || status == 2, 'Valid segment %d rejected (status %d)',startSegment,status);
    dwellSeen = false; completed = false;
    for seg = startSegment:25
        a = route(seg,:); b = route(seg+1,:); v = b-a;
        heading = atan2(v(2),v(1));
        u0 = 0; if seg == startSegment, u0 = 0.5; end
        for u = linspace(u0,1,30)
            point = a+u*v; counter = mod(counter+1,256);
            [~,~,status] = cavs_track_controller(point(1),point(2),heading,1,counter);
            if status == 2
                dwellSeen = true;
                for k=1:2001
                    if mod(k,50)==0, counter = mod(counter+1,256); end
                    [t,~,status] = cavs_track_controller(point(1),point(2),heading,1,counter);
                    if status == 2, assert(t == 0); end
                    if status ~= 2, break; end
                end
            end
            assert(status ~= 4, 'Fault on start segment %d, route segment %d',startSegment,seg);
            if status == 3, completed = true; break; end
        end
        if completed, break; end
    end
    assert(completed, 'Start segment %d did not complete',startSegment);
    if startSegment <= 12, assert(dwellSeen, 'Intersection stop missed for segment %d',startSegment); end
end
clear cavs_track_controller
[~,~,status] = cavs_track_controller(300,70,0,1,1);
assert(status == 4, 'A start facing against the route must fault');
clear cavs_track_controller
[~,~,status] = cavs_track_controller(300,140,pi,1,1);
assert(status == 4, 'An off-route start must fault');
% Positions slightly before the shared finish/start are common on reset.
% They must drive the next lap instead of repeatedly reporting completion.
for x = [400 405 410 420 425]
    clear cavs_track_controller
    [throttle,~,status] = cavs_track_controller(x,70,pi,0,1);
    assert(status == 0 && throttle == 0);
    [throttle,~,status] = cavs_track_controller(x,70,pi,1,2);
    assert(status == 1 && throttle > 0, 'Lap reset repeated at x=%g',x);
end
clear cavs_track_controller
[~,~,status] = cavs_track_controller(435,70,pi,1,1);
assert(status == 1, 'Approach to finish must remain active');
[~,~,status] = cavs_track_controller(415,70,pi,1,2);
assert(status == 3, 'Finish must still complete the lap');
[~,~,status] = cavs_track_controller(415,70,pi,0,3);
assert(status == 0, 'Disarm must reset the controller');
for counter = 4:50
    [throttle,~,status] = cavs_track_controller(415,70,pi,1,counter);
    assert(status == 1 && throttle > 0, 'Stationary reset repeatedly completed');
end
fprintf('PASS: 25 segment starts, stops, lap-reset offsets, reverse and off-route rejection\n');
