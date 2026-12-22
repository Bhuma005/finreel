import React from 'react';
import {Composition, registerRoot} from 'remotion';
import {EmergencyTest} from './EmergencyTest';
import timing from './emergency_test_timing.json';
registerRoot(()=> <Composition id="EmergencyTest" component={EmergencyTest} durationInFrames={Math.ceil(timing.duration*24)} fps={24} width={720} height={1280}/>);
