within ETAFactoryThemalSupplySystems.ThermalNetworks;
model CN
    extends ThermalSystemsControlLib.BaseClasses.Icons.Systems_Icon;
  parameter Modelica.Units.SI.Temperature T_start=288.15 "Start temperature of volumes";
  Interfaces.thermalNetworkState localState1 annotation (Placement(transformation(extent={{-60,100},{-40,120}})));
  Modelica.Fluid.Sources.FixedBoundary boundary(
    redeclare package Medium = Medium,
    p=200000,
    nPorts=1) annotation (Placement(transformation(extent={{-10,-10},{10,10}},
        rotation=90,
        origin={90,-58})));
  ThermalSystemsControlLib.Components.BufferStorage.StratifiedBufferStorage
                                                                  BufferStorage(
    redeclare package Medium2 = Medium,
    n_Seg=7,
    T_start_lower=T_start_lower_CN,
    T_start_mid=T_start_mid_CN,
    T_start_upper=T_start_upper_CN,
    redeclare package Medium1 = Medium)
                                    annotation (Placement(transformation(
        extent={{-10,-10},{10,10}},
        rotation=0,
        origin={-10,0})));
  Interfaces.thermalNetworkState_FMUConnector localState annotation (Placement(transformation(extent={{-80,80},{-100,100}})));
  inner Modelica.Fluid.System system(energyDynamics=Modelica.Fluid.Types.Dynamics.FixedInitial,
                                     T_start=T_start)  annotation (Placement(transformation(extent={{80,-100},{100,-80}})));
  input Interfaces.ambientState ambientState annotation (Placement(transformation(extent={{-10,-120},{10,-100}})));
  Interfaces.cnControl   controlAutomatic annotation (Placement(transformation(extent={{40,100},{60,120}})));
  ETAFactoryThemalSupplySystems.Systems.CN.eChillerSystem eChillerSystem(redeclare package Medium = Medium)
                                                                         annotation (Placement(transformation(extent={{-60,10},{-40,-10}})));
  Systems.CN.HVFAStorageSystem                                 HVFASystem(
    redeclare package Medium1 = Medium,
    redeclare package Medium2 = Medium,
  T_start_lower=T_start_ActiveStorage_lower_CN,
  T_start_upper=T_start_ActiveStorage_upper_CN,
    T_start_mid=T_start_ActiveStorage_mid_CN)   annotation (Placement(transformation(extent={{-100,10},{-80,-10}})));
  Modelica.Fluid.Interfaces.FluidPort_a port_a_HNLT_CN_producer_feed(redeclare package Medium = Medium) annotation (Placement(transformation(extent={{-110,-70},{-90,-50}})));
  Modelica.Fluid.Interfaces.FluidPort_b port_b_HNLT_HNLT_CN_producer_return(redeclare package Medium = Medium) annotation (Placement(transformation(extent={{-110,50},{-90,70}})));
  ThermalSystemsControlLib.Components.Pipes.PhysicalModels.Pipe pipe4(
    redeclare package Medium = Medium,
    length=100,
    diameter=0.04,
    n_Bending=10) annotation (Placement(transformation(
        extent={{10,-10},{-10,10}},
        rotation=90,
        origin={-30,30})));
  ThermalSystemsControlLib.Components.Pipes.PhysicalModels.Pipe pipe5(
    redeclare package Medium = Medium,
    length=100,
    diameter=0.04,
    n_Bending=10) annotation (Placement(transformation(
        extent={{-10,10},{10,-10}},
        rotation=90,
        origin={-30,-30})));
  ThermalSystemsControlLib.Components.Pipes.PhysicalModels.Pipe pipe6(
    redeclare package Medium = Medium,
    length=100,
    diameter=0.05,
    n_Bending=10) annotation (Placement(transformation(
        extent={{10,-10},{-10,10}},
        rotation=90,
        origin={-70,30})));
  ThermalSystemsControlLib.Components.Pipes.PhysicalModels.Pipe pipe7(
    redeclare package Medium = Medium,
    length=100,
    diameter=0.05,
    n_Bending=10) annotation (Placement(transformation(
        extent={{-10,10},{10,-10}},
        rotation=90,
        origin={-70,-30})));
  ThermalSystemsControlLib.Components.Pipes.PhysicalModels.Pipe pipe9(
    redeclare package Medium = Medium,
    length=100,
    diameter=0.05,
    n_Bending=10) annotation (Placement(transformation(
        extent={{10,10},{-10,-10}},
        rotation=90,
        origin={-50,50})));
  ThermalSystemsControlLib.Components.Pipes.PhysicalModels.Pipe pipe10(
    redeclare package Medium = Medium,
    length=100,
    diameter=0.05,
    n_Bending=10) annotation (Placement(transformation(
        extent={{-10,-10},{10,10}},
        rotation=90,
        origin={-50,-50})));
  Modelica.Fluid.Interfaces.FluidPort_b port_b_HNLT_CN_consumer_feed(redeclare package Medium = Medium) annotation (Placement(transformation(extent={{-110,-108},{-90,-88}})));
  Modelica.Fluid.Interfaces.FluidPort_a port_a_HNLT_CN_consumer_return(redeclare package Medium = Medium) annotation (Placement(transformation(extent={{-110,90},{-90,110}})));
  Modelica.Blocks.Interfaces.RealInput fHeatFlowRate_CentralMachineCooling "Connector of Real input signal" annotation (Placement(transformation(
        extent={{-20,-20},{20,20}},
        rotation=90,
        origin={72,-120})));
  parameter Modelica.Media.Interfaces.Types.Temperature T_start_lower_CN "Start value of lower buffer temperature";
  parameter Modelica.Media.Interfaces.Types.Temperature T_start_mid_CN "Start value of mid buffer temperature";
  parameter Modelica.Media.Interfaces.Types.Temperature T_start_upper_CN "Start value of upper buffer temperature";
  parameter Modelica.Units.SI.Temperature T_start_ActiveStorage_lower_CN "Start value for lower HVFA temperature";
  parameter Modelica.Units.SI.Temperature T_start_ActiveStorage_upper_CN "Start value for upper HVFA temperature";
  Modelica.Blocks.Interfaces.RealInput fVolumeFlowRate_CentralMachineCooling "Prescribed mass flow rate" annotation (Placement(transformation(
        extent={{-20,-20},{20,20}},
        rotation=90,
        origin={40,-120})));
  replaceable package Medium = Modelica.Media.Water.ConstantPropertyLiquidWater annotation (choicesAllMatching=true);
  ThermalSystemsControlLib.Components.Consumer.IdealConsumerSystem_DefinedMassFlow CentralMachineSupply(
    redeclare package Medium = Medium,
    V_int=0.005,
    T_start=T_start_lower_CN) annotation (Placement(transformation(
        extent={{-10,10},{10,-10}},
        rotation=270,
        origin={40,0})));
  ThermalSystemsControlLib.Components.Pipes.PhysicalModels.Pipe pipe1(
    redeclare package Medium = Medium,
    length=1,
    diameter=0.04,
    n_Bending=0)  annotation (Placement(transformation(
        extent={{-10,-10},{10,10}},
        rotation=90,
        origin={30,-30})));
  ThermalSystemsControlLib.Components.Pipes.PhysicalModels.Pipe pipe2(
    redeclare package Medium = Medium,
    length=1,
    diameter=0.04,
    n_Bending=0)  annotation (Placement(transformation(
        extent={{10,10},{-10,-10}},
        rotation=90,
        origin={30,30})));
  Modelica.Blocks.Math.Gain m3h_to_kgs1(k=1/3.6) annotation (Placement(transformation(
        extent={{-4,-4},{4,4}},
        rotation=90,
        origin={40,-86})));
  ThermalSystemsControlLib.Components.Pipes.PhysicalModels.Pipe pipe3(
    redeclare package Medium = Medium,
    length=10,
    diameter=0.04,
    n_Bending=0)  annotation (Placement(transformation(
        extent={{-10,-10},{10,10}},
        rotation=90,
        origin={-50,-70})));
  ThermalSystemsControlLib.Components.Pipes.PhysicalModels.Pipe pipe8(
    redeclare package Medium = Medium,
    length=10,
    diameter=0.04,
    n_Bending=0)  annotation (Placement(transformation(
        extent={{10,-10},{-10,10}},
        rotation=90,
        origin={-50,70})));
  ThermalSystemsControlLib.Components.Pipes.PhysicalModels.Pipe pipe11(
    redeclare package Medium = Medium,
    length=10,
    diameter=0.04,
    n_Bending=0)  annotation (Placement(transformation(
        extent={{10,-10},{-10,10}},
        rotation=90,
        origin={-50,-90})));
  ThermalSystemsControlLib.Components.Pipes.PhysicalModels.Pipe pipe12(
    redeclare package Medium = Medium,
    length=10,
    diameter=0.04,
    n_Bending=0)  annotation (Placement(transformation(
        extent={{-10,10},{10,-10}},
        rotation=90,
        origin={-26,90})));
  parameter Modelica.Media.Interfaces.Types.Temperature T_start_ActiveStorage_mid_CN "Start value of mid temperature";
equation
   //states
  localState1.fUpperTemperature =BufferStorage.localStorageState.fUpperTemperature;
  localState1.fMidTemperature =BufferStorage.localStorageState.fMidTemperature;
  localState1.fLowerTemperature =BufferStorage.localStorageState.fLowerTemperature;
  localState1.fUpperTemperature_ActiveStorage =HVFASystem.localStorageState.fUpperTemperature;
  localState1.fLowerTemperature_ActiveStorage =HVFASystem.localStorageState.fLowerTemperature;

  //controls
  HVFASystem.bSetStatusOnAutomatic = controlAutomatic.bSetStatusOn_HVFASystem;
  HVFASystem.bAlgorithmPermission = controlAutomatic.bAlgorithmPermission;
  HVFASystem.fSetPointAutomatic = 40;
  HVFASystem.bLoadingAutomatic = controlAutomatic.bLoading_HVFASystem;
  eChillerSystem.bSetStatusOnAutomatic = controlAutomatic.bSetStatusOn_eChiller;
  eChillerSystem.bAlgorithmPermission = controlAutomatic.bAlgorithmPermission;
  eChillerSystem.fSetPointAutomatic = controlAutomatic.fFeedTemperature;
  ambientState.fOutsideTemperature = eChillerSystem.fAmbientTemperature;
  connect(localState.thermalNetworkState1, localState1) annotation (Line(points={{-79,90},{-50,90},{-50,110}},
                                                                                                            color={0,0,0}));
  connect(pipe10.port_b, HVFASystem.port_a1) annotation (Line(points={{-60,-40},{-84,-40},{-84,-10}}, color={0,127,255}));
  connect(pipe7.port_a, HVFASystem.port_b2) annotation (Line(points={{-80,-20},{-80,-10}},           color={0,127,255}));
  connect(pipe9.port_a, HVFASystem.port_b1) annotation (Line(points={{-60,40},{-84,40},{-84,10}}, color={0,127,255}));
  connect(pipe6.port_b, HVFASystem.port_a2) annotation (Line(points={{-80,20},{-80,10}}, color={0,127,255}));
  connect(pipe4.port_b, eChillerSystem.port_a) annotation (Line(points={{-40,20},{-40,10}}, color={0,127,255}));
  connect(eChillerSystem.port_b, pipe5.port_a) annotation (Line(points={{-40,-10},{-40,-20}}, color={0,127,255}));
  connect(pipe4.port_a, BufferStorage.port_a1) annotation (Line(points={{-20,20},{-4,20},{-4,10}}, color={0,127,255}));
  connect(pipe5.port_b, BufferStorage.port_b1) annotation (Line(points={{-20,-20},{-4,-20},{-4,-10}}, color={0,127,255}));
  connect(BufferStorage.port_a2, pipe1.port_b) annotation (Line(points={{0,-10},{0,-20},{20,-20}}, color={0,127,255}));
  connect(pipe1.port_a, CentralMachineSupply.port_b) annotation (Line(points={{40,-20},{40,-10}}, color={0,127,255}));
  connect(pipe2.port_b, CentralMachineSupply.port_a) annotation (Line(points={{40,20},{40,10}}, color={0,127,255}));
  connect(pipe2.port_a, BufferStorage.port_b2) annotation (Line(points={{20,20},{0,20},{0,10}}, color={0,127,255}));
  connect(pipe1.port_a, boundary.ports[1]) annotation (Line(points={{40,-20},{90,-20},{90,-48}}, color={0,127,255}));
  connect(m3h_to_kgs1.u, fVolumeFlowRate_CentralMachineCooling) annotation (Line(points={{40,-90.8},{40,-120}}, color={0,0,127}));
  connect(CentralMachineSupply.Q_flow, fHeatFlowRate_CentralMachineCooling) annotation (Line(points={{52,0},{72,0},{72,-120}}, color={0,0,127}));
  connect(m3h_to_kgs1.y, CentralMachineSupply.m_flow_in) annotation (Line(points={{40,-81.6},{40,-40},{60,-40},{60,10},{52,10}}, color={0,0,127}));
  connect(pipe6.port_a, pipe4.port_b) annotation (Line(points={{-60,20},{-40,20}}, color={0,127,255}));
  connect(pipe7.port_b, pipe5.port_a) annotation (Line(points={{-60,-20},{-40,-20}}, color={0,127,255}));
  connect(pipe10.port_a, BufferStorage.port_a2) annotation (Line(points={{-40,-40},{0,-40},{0,-10}}, color={0,127,255}));
  connect(pipe9.port_b, BufferStorage.port_b2) annotation (Line(points={{-40,40},{0,40},{0,10}}, color={0,127,255}));
  connect(port_a_HNLT_CN_producer_feed, pipe3.port_b) annotation (Line(points={{-100,-60},{-60,-60}}, color={0,127,255}));
  connect(pipe3.port_a, BufferStorage.port_b1) annotation (Line(points={{-40,-60},{-4,-60},{-4,-10}}, color={0,127,255}));
  connect(port_b_HNLT_HNLT_CN_producer_return, pipe8.port_b) annotation (Line(points={{-100,60},{-60,60}}, color={0,127,255}));
  connect(BufferStorage.port_a1, pipe8.port_a) annotation (Line(points={{-4,10},{-4,60},{-40,60}}, color={0,127,255}));
  connect(port_b_HNLT_CN_consumer_feed, pipe11.port_b) annotation (Line(points={{-100,-98},{-98,-98},{-98,-100},{-60,-100}}, color={0,127,255}));
  connect(pipe11.port_a, BufferStorage.port_a2) annotation (Line(points={{-40,-100},{0,-100},{0,-10}}, color={0,127,255}));
  connect(port_a_HNLT_CN_consumer_return, pipe12.port_a) annotation (Line(points={{-100,100},{-64,100},{-64,124},{-36,124},{-36,100}}, color={0,127,255}));
  connect(pipe12.port_b, BufferStorage.port_b2) annotation (Line(points={{-16,100},{0,100},{0,10}}, color={0,127,255}));
  annotation (Icon(coordinateSystem(preserveAspectRatio=false)), Diagram(coordinateSystem(preserveAspectRatio=false)));
end CN;
