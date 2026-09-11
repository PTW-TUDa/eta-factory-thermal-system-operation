within ETAFactoryThemalSupplySystems.ThermalNetworks;
model HNLT
    extends ThermalSystemsControlLib.BaseClasses.Icons.Systems_Icon;
  parameter Modelica.Units.SI.Temperature T_start=318.15 "Start temperature of volumes";
  Interfaces.thermalNetworkState localState1 annotation (Placement(transformation(extent={{-60,100},{-40,120}})));
  Modelica.Fluid.Interfaces.FluidPort_b port_b_HNHT_HNLT_producer_return(redeclare package Medium = Medium) annotation (Placement(transformation(extent={{-110,-110},{-90,-90}})));
  Modelica.Fluid.Interfaces.FluidPort_a port_a_HNHT_HNLT_producer_feed(redeclare package Medium = Medium) annotation (Placement(transformation(extent={{-110,90},{-90,110}})));
  Modelica.Fluid.Sources.FixedBoundary boundary(
    p=200000,
    redeclare package Medium = Medium,
    nPorts=1) annotation (Placement(transformation(extent={{-10,-10},{10,10}},
        rotation=90,
        origin={54,-64})));
  ThermalSystemsControlLib.Components.BufferStorage.StratifiedBufferStorage
                                                                  BufferStorage(
    redeclare package Medium1 = Medium,
    n_Seg=7,
    T_start_lower=T_start_lower_HNLT,
    T_start_mid=T_start_mid_HNLT,
    T_start_upper=T_start_upper_HNLT,
    redeclare package Medium2 = Medium)                                                                   annotation (Placement(transformation(
        extent={{-10,-10},{10,10}},
        rotation=0,
        origin={70,0})));
  Interfaces.thermalNetworkState_FMUConnector localState annotation (Placement(transformation(extent={{-80,80},{-100,100}})));
  inner Modelica.Fluid.System system(energyDynamics=Modelica.Fluid.Types.Dynamics.FixedInitial,
                                     T_start=T_start)  annotation (Placement(transformation(extent={{80,-100},{100,-80}})));
  input Interfaces.ambientState ambientState annotation (Placement(transformation(extent={{-10,-120},{10,-100}})));
  Interfaces.hnltControl controlAutomatic annotation (Placement(transformation(extent={{40,100},{60,120}})));
  ETAFactoryThemalSupplySystems.Systems.HNLT.HVFAStorageSystem HVFASystem(
    redeclare package Medium1 = Medium,
    redeclare package Medium2 = Medium,
    T_start_lower=T_start_ActiveStorage_lower_HNLT,
    T_start_mid=T_start_ActiveStorage_mid_HNLT,
    T_start_upper=T_start_ActiveStorage_upper_HNLT) annotation (Placement(transformation(extent={{0,-10},{20,10}})));
  ThermalSystemsControlLib.Components.Pipes.PhysicalModels.Pipe pipe6(
    length=100,
    diameter=0.05,
    n_Bending=10,
    redeclare package Medium = Medium)
                  annotation (Placement(transformation(
        extent={{10,10},{-10,-10}},
        rotation=90,
        origin={30,30})));
  ThermalSystemsControlLib.Components.Pipes.PhysicalModels.Pipe pipe7(
    length=100,
    diameter=0.05,
    n_Bending=10,
    redeclare package Medium = Medium)
                  annotation (Placement(transformation(
        extent={{-10,-10},{10,10}},
        rotation=90,
        origin={30,-30})));
  ThermalSystemsControlLib.Components.Pipes.PhysicalModels.Pipe pipe9(
    length=100,
    diameter=0.05,
    n_Bending=10,
    redeclare package Medium = Medium)
                  annotation (Placement(transformation(
        extent={{10,-10},{-10,10}},
        rotation=90,
        origin={70,50})));
  ThermalSystemsControlLib.Components.Pipes.PhysicalModels.Pipe pipe10(
    length=100,
    diameter=0.05,
    n_Bending=10,
    redeclare package Medium = Medium)
                  annotation (Placement(transformation(
        extent={{-10,10},{10,-10}},
        rotation=90,
        origin={70,-50})));
  Modelica.Fluid.Interfaces.FluidPort_a port_a_HNLT_CN_producer_feed(redeclare package Medium = Medium) annotation (Placement(transformation(extent={{90,90},{110,110}})));
  Modelica.Fluid.Interfaces.FluidPort_b port_b_HNLT_CN_producer_return(redeclare package Medium = Medium) annotation (Placement(transformation(extent={{90,-110},{110,-90}})));
  Modelica.Fluid.Interfaces.FluidPort_a port_a_HNLT_CN_consumer_return(redeclare package Medium = Medium) annotation (Placement(transformation(extent={{90,-70},{110,-50}})));
  Modelica.Fluid.Interfaces.FluidPort_b port_b_HNLT_CN_consumer_feed(redeclare package Medium = Medium) annotation (Placement(transformation(extent={{90,50},{110,70}})));
  Modelica.Fluid.Interfaces.FluidPort_b port_b_HNHT_HNLT_consumer_feed(redeclare package Medium = Medium) annotation (Placement(transformation(extent={{-110,50},{-90,70}})));
  Modelica.Fluid.Interfaces.FluidPort_a port_a_HNHT_HNLT_consumer_return(redeclare package Medium = Medium) annotation (Placement(transformation(extent={{-110,-70},{-90,-50}})));
  Modelica.Blocks.Interfaces.RealInput fHeatFlowRate_Compressor "Input signal connector" annotation (Placement(transformation(
        extent={{-20,-20},{20,20}},
        rotation=90,
        origin={-70,-120})));
  parameter Modelica.Media.Interfaces.Types.Temperature T_start_lower_HNLT "Start value of lower buffer temperature";
  parameter Modelica.Media.Interfaces.Types.Temperature T_start_mid_HNLT "Start value of mid buffer temperature";
  parameter Modelica.Media.Interfaces.Types.Temperature T_start_upper_HNLT "Start value of upper buffer temperature";
  parameter Modelica.Units.SI.Temperature T_start_ActiveStorage_lower_HNLT "Start value for lower HVFA temperature";
  parameter Modelica.Units.SI.Temperature T_start_ActiveStorage_mid_HNLT "Start value for mid HVFA temperature";
  parameter Modelica.Units.SI.Temperature T_start_ActiveStorage_upper_HNLT "Start value for upper HVFA temperature";
  replaceable package Medium = Modelica.Media.Water.ConstantPropertyLiquidWater annotation (choicesAllMatching=true);
  ThermalSystemsControlLib.Components.Consumer.IdealConsumerSystem_DefinedMassFlow HNLT_Producer(
    redeclare package Medium = Medium,
    V_int=0.005,
    T_start=T_start_upper_HNLT) annotation (Placement(transformation(
        extent={{10,-10},{-10,10}},
        rotation=270,
        origin={-40,0})));
  Modelica.Blocks.Interfaces.RealInput fVolumeFlow_Compressor "Input signal connector" annotation (Placement(transformation(
        extent={{-20,-20},{20,20}},
        rotation=90,
        origin={-30,-120})));
  Modelica.Blocks.Math.Gain m3h_to_kgs1(k=1/3.6) annotation (Placement(transformation(
        extent={{-4,-4},{4,4}},
        rotation=90,
        origin={-70,-18})));
  ThermalSystemsControlLib.Components.Pipes.PhysicalModels.Pipe pipe1(
    length=1,
    diameter=0.05,
    n_Bending=10,
    redeclare package Medium = Medium)
                  annotation (Placement(transformation(
        extent={{10,10},{-10,-10}},
        rotation=90,
        origin={-10,30})));
  ThermalSystemsControlLib.Components.Pipes.PhysicalModels.Pipe pipe2(
    length=1,
    diameter=0.05,
    n_Bending=10,
    redeclare package Medium = Medium)
                  annotation (Placement(transformation(
        extent={{-10,-10},{10,10}},
        rotation=90,
        origin={-10,-30})));
  Modelica.Blocks.Interfaces.RealInput fHeatFlowRate_CentralMachineSupply "Input signal connector" annotation (Placement(transformation(
        extent={{-20,-20},{20,20}},
        rotation=90,
        origin={-154,-120})));
  Modelica.Blocks.Interfaces.RealInput fVolumeFlow_CentralMachineSupply "Input signal connector" annotation (Placement(transformation(
        extent={{-20,-20},{20,20}},
        rotation=90,
        origin={-120,-120})));
  ThermalSystemsControlLib.Components.Consumer.IdealConsumerSystem_DefinedMassFlow HNLT_Consumer(
    redeclare package Medium = Medium,
    V_int=0.005,
    T_start=T_start_upper_HNLT) annotation (Placement(transformation(
        extent={{-10,-10},{10,10}},
        rotation=270,
        origin={120,2})));
  ThermalSystemsControlLib.Components.Pipes.PhysicalModels.Pipe pipe5(
    length=1,
    diameter=0.05,
    n_Bending=10,
    redeclare package Medium = Medium)
                  annotation (Placement(transformation(
        extent={{-10,-10},{10,10}},
        rotation=90,
        origin={100,-28})));
  ThermalSystemsControlLib.Components.Pipes.PhysicalModels.Pipe pipe8(
    length=1,
    diameter=0.05,
    n_Bending=10,
    redeclare package Medium = Medium)
                  annotation (Placement(transformation(
        extent={{10,10},{-10,-10}},
        rotation=90,
        origin={98,30})));
  Modelica.Blocks.Interfaces.RealInput fHeatFlowRate_OuterCapillaryTubeMats "Input signal connector" annotation (Placement(transformation(
        extent={{-20,-20},{20,20}},
        rotation=90,
        origin={120,-120})));
  Modelica.Blocks.Interfaces.RealInput fVolumeFlow_OuterCapillaryTubeMats "Input signal connector" annotation (Placement(transformation(
        extent={{-20,-20},{20,20}},
        rotation=90,
        origin={154,-120})));
  Modelica.Blocks.Math.Gain m3h_to_kgs3(k=1/3.6) annotation (Placement(transformation(
        extent={{-4,-4},{4,4}},
        rotation=90,
        origin={154,-78})));
  ThermalSystemsControlLib.Components.Pipes.PhysicalModels.Pipe pipe11(
    length=1,
    diameter=0.05,
    n_Bending=10,
    redeclare package Medium = Medium)
                  annotation (Placement(transformation(
        extent={{10,-10},{-10,10}},
        rotation=90,
        origin={-74,-90})));
  ThermalSystemsControlLib.Components.Pipes.PhysicalModels.Pipe pipe12(
    length=1,
    diameter=0.05,
    n_Bending=10,
    redeclare package Medium = Medium)
                  annotation (Placement(transformation(
        extent={{-10,-10},{10,10}},
        rotation=90,
        origin={-10,90})));
  ThermalSystemsControlLib.Components.Pipes.PhysicalModels.Pipe pipe13(
    length=1,
    diameter=0.05,
    n_Bending=10,
    redeclare package Medium = Medium)
                  annotation (Placement(transformation(
        extent={{-10,-10},{10,10}},
        rotation=90,
        origin={-70,50})));
  ThermalSystemsControlLib.Components.Pipes.PhysicalModels.Pipe pipe14(
    length=1,
    diameter=0.05,
    n_Bending=10,
    redeclare package Medium = Medium)
                  annotation (Placement(transformation(
        extent={{-10,-10},{10,10}},
        rotation=90,
        origin={-70,-70})));
  ThermalSystemsControlLib.Components.Pipes.PhysicalModels.Pipe pipe15(
    length=1,
    diameter=0.05,
    n_Bending=10,
    redeclare package Medium = Medium)
                  annotation (Placement(transformation(
        extent={{-10,-10},{10,10}},
        rotation=90,
        origin={90,-76})));
  ThermalSystemsControlLib.Components.Pipes.PhysicalModels.Pipe pipe16(
    length=1,
    diameter=0.05,
    n_Bending=10,
    redeclare package Medium = Medium)
                  annotation (Placement(transformation(
        extent={{10,10},{-10,-10}},
        rotation=90,
        origin={90,84})));
  ThermalSystemsControlLib.Components.Pipes.PhysicalModels.Pipe pipe17(
    length=1,
    diameter=0.05,
    n_Bending=10,
    redeclare package Medium = Medium)
                  annotation (Placement(transformation(
        extent={{-10,-10},{10,10}},
        rotation=90,
        origin={78,90})));
  ThermalSystemsControlLib.Components.Pipes.PhysicalModels.Pipe pipe18(
    length=1,
    diameter=0.05,
    n_Bending=10,
    redeclare package Medium = Medium)
                  annotation (Placement(transformation(
        extent={{10,10},{-10,-10}},
        rotation=90,
        origin={62,-90})));
  Modelica.Blocks.Math.Add add annotation (Placement(transformation(
        extent={{-10,-10},{10,10}},
        rotation=90,
        origin={-146,-36})));
  Modelica.Blocks.Math.Gain kW_to_W3(k=1000) annotation (Placement(transformation(
        extent={{-4,-4},{4,4}},
        rotation=90,
        origin={-146,-14})));
  Modelica.Blocks.Math.Add add1 annotation (Placement(transformation(
        extent={{-10,-10},{10,10}},
        rotation=90,
        origin={-70,-38})));
equation
   //states
  localState1.fUpperTemperature = BufferStorage.localStorageState.fUpperTemperature;
  localState1.fMidTemperature = BufferStorage.localStorageState.fMidTemperature;
  localState1.fLowerTemperature = BufferStorage.localStorageState.fLowerTemperature;
  localState1.fUpperTemperature_ActiveStorage =HVFASystem.localStorageState.fUpperTemperature;
  localState1.fLowerTemperature_ActiveStorage =HVFASystem.localStorageState.fLowerTemperature;

  //controls
  HVFASystem.bSetStatusOnAutomatic = controlAutomatic.bSetStatusOn_HVFASystem;
  HVFASystem.bAlgorithmPermission = controlAutomatic.bAlgorithmPermission;
  HVFASystem.fSetPointAutomatic = 70;
  HVFASystem.bLoadingAutomatic = controlAutomatic.bLoading_HVFASystem;

  connect(localState.thermalNetworkState1, localState1) annotation (Line(points={{-79,90},{-50,90},{-50,110}}, color={0,0,0}));
  connect(HVFASystem.port_a1, pipe9.port_b) annotation (Line(points={{16,10},{16,44},{54,44},{54,40},{60,40}},
                                                                                                  color={0,127,255}));
  connect(HVFASystem.port_b1, pipe10.port_a) annotation (Line(points={{16,-10},{16,-40},{60,-40}},    color={0,127,255}));
  connect(HVFASystem.port_a2, pipe7.port_b) annotation (Line(points={{20,-10},{20,-20}},   color={0,127,255}));
  connect(HVFASystem.port_b2, pipe6.port_a) annotation (Line(points={{20,10},{20,20}},   color={0,127,255}));
  connect(BufferStorage.port_b2, pipe9.port_a) annotation (Line(points={{80,10},{80,40}}, color={0,127,255}));
  connect(pipe6.port_b, BufferStorage.port_a1) annotation (Line(points={{40,20},{40,16},{76,16},{76,10}}, color={0,127,255}));
  connect(pipe7.port_a, BufferStorage.port_b1) annotation (Line(points={{40,-20},{76,-20},{76,-10}}, color={0,127,255}));
  connect(pipe10.port_b, BufferStorage.port_a2) annotation (Line(points={{80,-40},{80,-10}}, color={0,127,255}));
  connect(HNLT_Producer.port_b, pipe1.port_a) annotation (Line(points={{-40,10},{-40,20},{-20,20}}, color={0,127,255}));
  connect(HNLT_Producer.port_a, pipe2.port_b) annotation (Line(points={{-40,-10},{-40,-20},{-20,-20}}, color={0,127,255}));
  connect(boundary.ports[1], pipe10.port_a) annotation (Line(points={{54,-54},{54,-40},{60,-40}}, color={0,127,255}));
  connect(BufferStorage.port_b2, pipe8.port_a) annotation (Line(points={{80,10},{80,20},{88,20}}, color={0,127,255}));
  connect(pipe8.port_b, HNLT_Consumer.port_a) annotation (Line(points={{108,20},{120,20},{120,12}}, color={0,127,255}));
  connect(pipe2.port_a, pipe7.port_b) annotation (Line(points={{0,-20},{20,-20}}, color={0,127,255}));
  connect(pipe1.port_b, pipe6.port_a) annotation (Line(points={{0,20},{20,20}}, color={0,127,255}));
  connect(BufferStorage.port_a2, pipe5.port_b) annotation (Line(points={{80,-10},{82,-10},{82,-18},{90,-18}}, color={0,127,255}));
  connect(HNLT_Consumer.port_b, pipe5.port_a) annotation (Line(points={{120,-8},{120,-18},{110,-18}}, color={0,127,255}));
  connect(fVolumeFlow_OuterCapillaryTubeMats, m3h_to_kgs3.u) annotation (Line(points={{154,-120},{154,-82.8}}, color={0,0,127}));
  connect(HNLT_Consumer.m_flow_in, m3h_to_kgs3.y) annotation (Line(points={{108,12},{108,-73.6},{154,-73.6}}, color={0,0,127}));
  connect(fHeatFlowRate_OuterCapillaryTubeMats, HNLT_Consumer.Q_flow) annotation (Line(points={{120,-120},{120,-12},{96,-12},{96,2},{108,2}}, color={0,0,127}));
  connect(pipe11.port_b, port_b_HNHT_HNLT_producer_return) annotation (Line(points={{-84,-100},{-100,-100}}, color={0,127,255}));
  connect(pipe11.port_a, BufferStorage.port_b1) annotation (Line(points={{-64,-100},{32,-100},{32,-32},{76,-32},{76,-10}}, color={0,127,255}));
  connect(pipe12.port_b, port_a_HNHT_HNLT_producer_feed) annotation (Line(points={{-20,100},{-36,100},{-36,124},{-100,124},{-100,100}}, color={0,127,255}));
  connect(pipe12.port_a, BufferStorage.port_a1) annotation (Line(points={{0,100},{50,100},{50,26},{76,26},{76,10}}, color={0,127,255}));
  connect(port_b_HNHT_HNLT_consumer_feed, pipe13.port_b) annotation (Line(points={{-100,60},{-80,60}}, color={0,127,255}));
  connect(pipe13.port_a, pipe8.port_a) annotation (Line(points={{-60,60},{88,60},{88,20}}, color={0,127,255}));
  connect(port_a_HNHT_HNLT_consumer_return, pipe14.port_b) annotation (Line(points={{-100,-60},{-80,-60}}, color={0,127,255}));
  connect(pipe14.port_a, BufferStorage.port_a2) annotation (Line(points={{-60,-60},{80,-60},{80,-10}}, color={0,127,255}));
  connect(pipe14.port_a, pipe10.port_b) annotation (Line(points={{-60,-60},{80,-60},{80,-40}}, color={0,127,255}));
  connect(port_a_HNLT_CN_consumer_return, pipe15.port_a) annotation (Line(points={{100,-60},{100,-66}}, color={0,127,255}));
  connect(pipe15.port_b, pipe10.port_b) annotation (Line(points={{80,-66},{80,-40}}, color={0,127,255}));
  connect(pipe16.port_b, port_b_HNLT_CN_consumer_feed) annotation (Line(points={{100,74},{100,60}}, color={0,127,255}));
  connect(pipe16.port_a, BufferStorage.port_b2) annotation (Line(points={{80,74},{80,10}}, color={0,127,255}));
  connect(port_a_HNLT_CN_producer_feed, pipe17.port_a) annotation (Line(points={{100,100},{88,100}}, color={0,127,255}));
  connect(pipe17.port_b, BufferStorage.port_a1) annotation (Line(points={{68,100},{76,100},{76,10}}, color={0,127,255}));
  connect(pipe18.port_b, port_b_HNLT_CN_producer_return) annotation (Line(points={{72,-100},{72,-104},{76,-104},{76,-100},{100,-100}}, color={0,127,255}));
  connect(BufferStorage.port_b1, pipe18.port_a) annotation (Line(points={{76,-10},{76,-22},{52,-22},{52,-100}}, color={0,127,255}));
  connect(add.u1, fHeatFlowRate_CentralMachineSupply) annotation (Line(points={{-152,-48},{-154,-48},{-154,-120}}, color={0,0,127}));
  connect(fHeatFlowRate_Compressor, add.u2) annotation (Line(points={{-70,-120},{-70,-56},{-86,-56},{-86,-46},{-132,-46},{-132,-48},{-140,-48}}, color={0,0,127}));
  connect(kW_to_W3.u, add.y) annotation (Line(points={{-146,-18.8},{-146,-25}}, color={0,0,127}));
  connect(HNLT_Producer.Q_flow, kW_to_W3.y) annotation (Line(points={{-52,0},{-146,0},{-146,-9.6}}, color={0,0,127}));
  connect(add1.y, m3h_to_kgs1.u) annotation (Line(points={{-70,-27},{-70,-22.8}}, color={0,0,127}));
  connect(HNLT_Producer.m_flow_in, m3h_to_kgs1.y) annotation (Line(points={{-52,-10},{-70,-10},{-70,-13.6}}, color={0,0,127}));
  connect(add1.u2, fVolumeFlow_Compressor) annotation (Line(points={{-64,-50},{-50,-50},{-50,-96},{-30,-96},{-30,-120}}, color={0,0,127}));
  connect(fVolumeFlow_CentralMachineSupply, add1.u1) annotation (Line(points={{-120,-120},{-120,-44},{-84,-44},{-84,-50},{-76,-50}}, color={0,0,127}));
  annotation (Icon(coordinateSystem(preserveAspectRatio=false)), Diagram(coordinateSystem(preserveAspectRatio=false)));
end HNLT;
