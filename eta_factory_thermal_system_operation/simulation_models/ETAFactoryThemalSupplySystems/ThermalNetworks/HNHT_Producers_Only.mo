within ETAFactoryThemalSupplySystems.ThermalNetworks;
model HNHT_Producers_Only
  extends ThermalSystemsControlLib.BaseClasses.Icons.Systems_Icon;

  parameter Modelica.Units.SI.Temperature T_start=T_start
                                                         "Start value of volume temperatures" annotation (Dialog(group="Temperatures"));

  parameter Modelica.Units.SI.Temperature BufferStorage_T_start_lower=BufferStorage_T_start_lower
                                                                             "Start value of buffer storage lower temperature" annotation (Dialog(group="Temperatures"));
  parameter Modelica.Units.SI.Temperature BufferStorage_T_start_mid=BufferStorage_T_start_mid
                                                                           "Start value of buffer storage mid temperature" annotation (Dialog(group="Temperatures"));
  parameter Modelica.Units.SI.Temperature BufferStorage_T_start_upper=BufferStorage_T_start_upper
                                                                             "Start value of buffer storage upper temperature" annotation (Dialog(group="Temperatures"));

  parameter Modelica.Units.SI.Temperature VSIStorageSystem_T_start_lower=VSIStorageSystem_T_start_lower
                                                                                "Start value of active storage lower temperature" annotation (Dialog(group="Temperatures"));
  parameter Modelica.Units.SI.Temperature VSIStorageSystem_T_start_mid=VSIStorageSystem_T_start_mid
                                                                              "Start value of active storage mid temperature" annotation (Dialog(group="Temperatures"));
  parameter Modelica.Units.SI.Temperature VSIStorageSystem_T_start_upper=VSIStorageSystem_T_start_upper
                                                                                "Start value of active storage upper temperature" annotation (Dialog(group="Temperatures"));
  parameter Integer VSIStorageSystem_n_Seg_per_Valve=3 "Number of volume segments VSI Storage" annotation (Dialog(group="Parameter Identification"));
  parameter Integer BufferStorage_n_Seg=11 "Number of volume segments Buffer Storage" annotation (Dialog(group="Parameter Identification"));
  parameter Modelica.Units.SI.Power CHP1System_P_el_nominal=6e3 "Nominal electrical power CHP1" annotation (Dialog(group="Parameter Identification"));
  parameter Modelica.Units.SI.Power CHP1System_P_gas_nominal=22.2e3 "Nominal gas consumption CHP1" annotation (Dialog(group="Parameter Identification"));
  parameter Modelica.Units.SI.PressureDifference CHP1System_dp_nominal=5000 "Nominal pressure drop CHP1" annotation (Dialog(group="Parameter Identification"));
  parameter Modelica.Units.SI.Power CHP2System_P_el_nominal=8.5e3 "Nominal electrical power CHP2" annotation (Dialog(group="Parameter Identification"));
  parameter Modelica.Units.SI.Power CHP2System_P_gas_nominal=30.1e3 "Nominal gas consumption CHP2" annotation (Dialog(group="Parameter Identification"));
  parameter Modelica.Units.SI.PressureDifference CHP2System_dp_nominal=5000 "Nominal pressure drop CHP2" annotation (Dialog(group="Parameter Identification"));
  parameter Modelica.Units.SI.Power CondensingBoilerSystem_P_gas_nominal=26e3 "Nominal gas consumption Condensing Boiler" annotation (Dialog(group="Parameter Identification"));
  parameter Modelica.Units.SI.PressureDifference CondensingBoilerSystem_dp_nominal(displayUnit="Pa")=1   "Nominal pressure drop Condensing Boiler" annotation (Dialog(group="Parameter Identification"));
  parameter Modelica.Units.SI.PressureDifference VSIStorageSystem_dp_nominal(displayUnit="Pa")=1   "Nominal pressure drop VSIStorage" annotation (Dialog(group="Parameter Identification"));

  ETAFactoryThemalSupplySystems.Systems.HNHT.CHP1System CHP1System(
    redeclare package Medium = Medium,
    CHP1System_P_el_nominal=CHP1System_P_el_nominal,
    CHP1System_P_gas_nominal=CHP1System_P_gas_nominal,
    CHP1System_dp_nominal=CHP1System_dp_nominal,
    CHP1System_P_gas_calibration_factor=CHP1System_P_gas_calibration_factor,
    use_PressureLoss=use_PressureLoss)                             annotation (Placement(transformation(extent={{-20,-10},{0,10}})));
  ETAFactoryThemalSupplySystems.Systems.HNHT.CondensingBoilerSystem CondensingBoilerSystem(
    redeclare package Medium = Medium,                                                     CondensingBoilerSystem_P_gas_nominal=CondensingBoilerSystem_P_gas_nominal,
    CondensingBoilerSystem_P_gas_calibration_factor=CondensingBoilerSystem_P_gas_calibration_factor,
    use_PressureLoss=use_PressureLoss)                                                     annotation (Placement(transformation(extent={{-120,-10},{-100,10}})));
  ETAFactoryThemalSupplySystems.Systems.HNHT.CHP2System CHP2System(
    redeclare package Medium = Medium,
    CHP2System_P_el_nominal=CHP2System_P_el_nominal,
    CHP2System_P_gas_nominal=CHP2System_P_gas_nominal,
    CHP2System_dp_nominal=CHP2System_dp_nominal,
    CHP2System_P_gas_calibration_factor=CHP2System_P_gas_calibration_factor,
    use_PressureLoss=use_PressureLoss)                             annotation (Placement(transformation(extent={{-60,-10},{-40,10}})));
  ThermalSystemsControlLib.Components.BufferStorage.StratifiedBufferStorage BufferStorage(
    V=0.95,
    n_Seg=BufferStorage_n_Seg,
    T_start_lower=BufferStorage_T_start_lower,
    T_start_mid=BufferStorage_T_start_mid,
    T_start_upper=BufferStorage_T_start_upper,
    redeclare package Medium2 = Medium,
    redeclare package Medium1 = Medium) annotation (Placement(transformation(
        extent={{-10,-10},{10,10}},
        rotation=0,
        origin={30,0})));
  output Interfaces.thermalNetworkState localState1 annotation (Placement(transformation(extent={{40,100},{60,120}})));
  input Interfaces.hnhtControl controlAutomatic annotation (Placement(transformation(extent={{-60,100},{-40,120}})));
  Modelica.Fluid.Sources.FixedBoundary boundary(
    redeclare package Medium = Medium,
    p=200000,
    nPorts=1) annotation (Placement(transformation(extent={{228,-50},{208,-30}})));
  input Interfaces.ambientState ambientState annotation (Placement(transformation(extent={{-10,-120},{10,-100}})));
  Interfaces.thermalNetworkState_FMUConnector localState annotation (Placement(transformation(extent={{80,80},{100,100}})));
  inner Modelica.Fluid.System system(
    allowFlowReversal=true,          energyDynamics=Modelica.Fluid.Types.Dynamics.FixedInitial,
                                     T_start=T_start)  annotation (Placement(transformation(extent={{-100,-100},{-80,-80}})));
  ETAFactoryThemalSupplySystems.Systems.HNHT.VSIStorageSystem VSIStorageSystem(
    redeclare package Medium1 = Medium,
    redeclare package Medium2 = Medium,
    T_start_lower=VSIStorageSystem_T_start_lower,
    T_start_mid=VSIStorageSystem_T_start_mid,
    T_start_upper=VSIStorageSystem_T_start_upper,
    use_PressureLoss=use_PressureLoss,
    redeclare package Medium = Medium,
    n_Seg_per_Valve=VSIStorageSystem_n_Seg_per_Valve)                    annotation (Placement(transformation(extent={{20,74},{40,54}})));
  ThermalSystemsControlLib.Components.Pipes.PhysicalModels.Pipe pipe(
    redeclare package Medium = Medium,
    use_PressureLoss=use_PressureLoss,
    use_HeatLoss=false,
    length=7.95,
    diameter=0.05,
    n_Bending=12) annotation (Placement(transformation(
        extent={{-10,-10},{10,10}},
        rotation=270,
        origin={10,30})));
  ThermalSystemsControlLib.Components.Pipes.PhysicalModels.Pipe pipe1(
    redeclare package Medium = Medium,
    use_PressureLoss=use_PressureLoss,
    use_HeatLoss=false,
    length=7.95,
    diameter=0.05,
    n_Bending=12) annotation (Placement(transformation(
        extent={{-10,-10},{10,10}},
        rotation=90,
        origin={10,-30})));
  ThermalSystemsControlLib.Components.Pipes.PhysicalModels.Pipe pipe2(
    redeclare package Medium = Medium,
    use_PressureLoss=use_PressureLoss,
    use_HeatLoss=false,
    length=1.6,
    diameter=0.05,
    n_Bending=0) annotation (Placement(transformation(
        extent={{-10,-10},{10,10}},
        rotation=270,
        origin={-30,30})));
  ThermalSystemsControlLib.Components.Pipes.PhysicalModels.Pipe pipe3(
    redeclare package Medium = Medium,
    use_PressureLoss=use_PressureLoss,
    use_HeatLoss=false,
    length=1.6,
    diameter=0.05,
    n_Bending=0) annotation (Placement(transformation(
        extent={{-10,-10},{10,10}},
        rotation=90,
        origin={-30,-30})));
  ThermalSystemsControlLib.Components.Pipes.PhysicalModels.Pipe pipe4(
    redeclare package Medium = Medium,
    use_PressureLoss=use_PressureLoss,
    use_HeatLoss=false,
    length=12,
    diameter=0.05,
    n_Bending=6) annotation (Placement(transformation(
        extent={{-10,-10},{10,10}},
        rotation=270,
        origin={-70,30})));
  ThermalSystemsControlLib.Components.Pipes.PhysicalModels.Pipe pipe5(
    redeclare package Medium = Medium,
    use_PressureLoss=use_PressureLoss,
    use_HeatLoss=false,
    length=12,
    diameter=0.05,
    n_Bending=6) annotation (Placement(transformation(
        extent={{-10,-10},{10,10}},
        rotation=90,
        origin={-56,-30})));
  ThermalSystemsControlLib.Components.Pipes.PhysicalModels.Pipe pipe8(
    redeclare package Medium = Medium,
    use_PressureLoss=use_PressureLoss,
    use_HeatLoss=false,
    length=11.15,
    diameter=0.05,
    n_Bending=13) annotation (Placement(transformation(
        extent={{-10,-10},{10,10}},
        rotation=270,
        origin={80,30})));
  ThermalSystemsControlLib.Components.Pipes.PhysicalModels.Pipe pipe9(
    redeclare package Medium = Medium,
    use_PressureLoss=use_PressureLoss,
    use_HeatLoss=false,
    length=11.15,
    diameter=0.05,
    n_Bending=13) annotation (Placement(transformation(
        extent={{-10,-10},{10,10}},
        rotation=90,
        origin={70,-30})));
  ThermalSystemsControlLib.Components.Pipes.PhysicalModels.Pipe pipe10(
    redeclare package Medium = Medium,
    use_PressureLoss=use_PressureLoss,
    use_HeatLoss=false,
    length=7.5,
    diameter=0.04,
    n_Bending=8) annotation (Placement(transformation(
        extent={{-10,-10},{10,10}},
        rotation=270,
        origin={184,30})));
  ThermalSystemsControlLib.Components.Pipes.PhysicalModels.Pipe pipe11(
    redeclare package Medium = Medium,
    use_PressureLoss=use_PressureLoss,
    use_HeatLoss=false,
    length=7.5,
    diameter=0.04,
    n_Bending=8) annotation (Placement(transformation(
        extent={{-10,-10},{10,10}},
        rotation=90,
        origin={184,-30})));
  ThermalSystemsControlLib.Components.Pipes.PhysicalModels.Pipe pipe12(
    redeclare package Medium = Medium,
    use_PressureLoss=use_PressureLoss,
    use_HeatLoss=false,
    length=12,
    diameter=0.05,
    n_Bending=3) annotation (Placement(transformation(
        extent={{10,-10},{-10,10}},
        rotation=90,
        origin={-8,84})));
  ThermalSystemsControlLib.Components.Pipes.PhysicalModels.Pipe pipe15(
    redeclare package Medium = Medium,
    use_PressureLoss=use_PressureLoss,
    use_HeatLoss=false,
    length=12,
    diameter=0.05,
    n_Bending=3) annotation (Placement(transformation(
        extent={{10,-10},{-10,10}},
        rotation=90,
        origin={56,84})));
  Modelica.Blocks.Math.Gain kW_to_W1(k=1000) annotation (Placement(transformation(
        extent={{-4,-4},{4,4}},
        rotation=90,
        origin={54,-10})));
  Modelica.Blocks.Interfaces.RealInput fHeatFlowRate_StaticHeating "Input signal connector" annotation (Placement(transformation(
        extent={{-20,-20},{20,20}},
        rotation=90,
        origin={-80,-120})));
  Modelica.Blocks.Interfaces.RealInput fHeatFlowRate_CentralMachineHeating "Input signal connector" annotation (Placement(transformation(
        extent={{-20,-20},{20,20}},
        rotation=90,
        origin={164,-120})));
  Modelica.Blocks.Interfaces.RealInput fHeatFlowRate_HeatExchanger1 annotation (Placement(transformation(
        extent={{-20,-20},{20,20}},
        rotation=90,
        origin={80,-120})));
  Modelica.Blocks.Interfaces.RealInput fVolumeFlow_HeatExchanger1 "Prescribed mass flow rate" annotation (Placement(transformation(
        extent={{-20,-20},{20,20}},
        rotation=90,
        origin={120,-120})));
  Modelica.Blocks.Math.Gain kW_to_W2(k=1000) annotation (Placement(transformation(
        extent={{-4,-4},{4,4}},
        rotation=90,
        origin={100,-56})));
  Modelica.Blocks.Interfaces.RealInput fVolumeFlow_CentralMachineHeating "Input signal connector" annotation (Placement(transformation(
        extent={{-20,-20},{20,20}},
        rotation=90,
        origin={220,-120})));
  Modelica.Blocks.Math.Gain kW_to_W3(k=1000) annotation (Placement(transformation(
        extent={{-4,-4},{4,4}},
        rotation=90,
        origin={164,-10})));
  Modelica.Blocks.Interfaces.RealInput fVolumeFlow_StaticHeating "Input signal connector" annotation (Placement(transformation(
        extent={{-20,-20},{20,20}},
        rotation=90,
        origin={-40,-120})));
  ThermalSystemsControlLib.Components.Consumer.IdealConsumerSystem_DefinedMassFlow HeatExchanger1System(
    redeclare package Medium = Medium,                                                                  V_int=0.005,T_start=BufferStorage_T_start_upper,
    min_return_temp_m_flow_increaser=308.15)                                                            annotation (Placement(transformation(
        extent={{-10,-10},{10,10}},
        rotation=270,
        origin={132,2})));
  ThermalSystemsControlLib.Components.Consumer.IdealConsumerSystem_DefinedMassFlow CentralMachineHeatingSystem(
    redeclare package Medium = Medium,                                                                         V_int=0.005,
                                                                                                                          T_start=BufferStorage_T_start_upper)
                                                                                                               annotation (Placement(transformation(
        extent={{-10,-10},{10,10}},
        rotation=270,
        origin={194,0})));
  ThermalSystemsControlLib.Components.Consumer.IdealConsumerSystem_DefinedMassFlow StaticHeatingSystem(
    redeclare package Medium = Medium,                                                                 V_int=0.005,T_start=BufferStorage_T_start_upper)
                                                                                                       annotation (Placement(transformation(
        extent={{-10,-10},{10,10}},
        rotation=270,
        origin={78,0})));
  ThermalSystemsControlLib.Components.Pipes.PhysicalModels.Pipe pipe6(
    redeclare package Medium = Medium,
    use_PressureLoss=use_PressureLoss,
    use_HeatLoss=false,
    length=5,
    diameter=0.04,
    n_Bending=5) annotation (Placement(transformation(
        extent={{-10,-10},{10,10}},
        rotation=270,
        origin={122,30})));
  ThermalSystemsControlLib.Components.Pipes.PhysicalModels.Pipe pipe7(
    redeclare package Medium = Medium,
    use_PressureLoss=use_PressureLoss,
    use_HeatLoss=false,
    length=5,
    diameter=0.04,
    n_Bending=5) annotation (Placement(transformation(
        extent={{10,-10},{-10,10}},
        rotation=270,
        origin={122,-30})));
  Modelica.Blocks.Math.Gain m3h_to_kgs1(k=1/3.6) annotation (Placement(transformation(
        extent={{-4,-4},{4,4}},
        rotation=90,
        origin={60,-70})));
  Modelica.Blocks.Math.Gain m3h_to_kgs2(k=1/3.6) annotation (Placement(transformation(
        extent={{-4,-4},{4,4}},
        rotation=90,
        origin={120,-76})));
  Modelica.Blocks.Math.Gain m3h_to_kgs3(k=1/3.6) annotation (Placement(transformation(
        extent={{-4,-4},{4,4}},
        rotation=90,
        origin={176,-62})));
  ThermalSystemsControlLib.Components.Pipes.PhysicalModels.PressureDrop CondensingBoilerSystem_pressureDrop(
    redeclare package Medium = Medium,                                                                      dp_nominal(displayUnit="Pa") = CondensingBoilerSystem_dp_nominal, m_flow_nominal=0.3)
                                                                                                                                                                                                annotation (Placement(transformation(
        extent={{-10,-10},{10,10}},
        rotation=90,
        origin={-86,-30})));
  ThermalSystemsControlLib.Components.Pipes.PhysicalModels.PressureDrop VSIStorageSystem_pressureDrop_discharge(
    redeclare package Medium = Medium,                                                                          dp_nominal(displayUnit="Pa") = VSIStorageSystem_dp_nominal, m_flow_nominal=1) annotation (Placement(transformation(
        extent={{-10,-10},{10,10}},
        rotation=0,
        origin={-28,52})));
  ThermalSystemsControlLib.Components.Pipes.PhysicalModels.PressureDrop VSIStorageSystem_pressureDrop_charge(
    redeclare package Medium = Medium,                                                                       dp_nominal(displayUnit="Pa") = VSIStorageSystem_dp_nominal, m_flow_nominal=1) annotation (Placement(transformation(
        extent={{-10,-10},{10,10}},
        rotation=180,
        origin={60,46})));
  parameter Real CHP1System_P_gas_calibration_factor=1 "calibration factor for gas consumption" annotation (Dialog(group="Parameter Identification"));
  parameter Real CHP2System_P_gas_calibration_factor=1 "calibration factor for gas consumption" annotation (Dialog(group="Parameter Identification"));
  parameter Real CondensingBoilerSystem_P_gas_calibration_factor=1 "calibration factor for gas consumption" annotation (Dialog(group="Parameter Identification"));
  replaceable package Medium = Modelica.Media.Water.ConstantPropertyLiquidWater annotation (choicesAllMatching=true);

  parameter Boolean use_PressureLoss=true "= true to consider pressure loss";
equation
  //states
  localState1.fUpperTemperature =BufferStorage.localStorageState.fUpperTemperature;
  localState1.fMidTemperature =BufferStorage.localStorageState.fMidTemperature;
  localState1.fLowerTemperature =BufferStorage.localStorageState.fLowerTemperature;
  localState1.fUpperTemperature_ActiveStorage =VSIStorageSystem.localStorageState.fUpperTemperature;
  localState1.fLowerTemperature_ActiveStorage =VSIStorageSystem.localStorageState.fLowerTemperature;

  //controls
  CondensingBoilerSystem.bSetStatusOnAutomatic = controlAutomatic.bSetStatusOn_CondensingBoiler;
  CondensingBoilerSystem.bAlgorithmPermission = controlAutomatic.bAlgorithmPermission;
  CondensingBoilerSystem.fSetPointAutomatic = controlAutomatic.fFeedTemperature;

  CHP1System.bSetStatusOnAutomatic = controlAutomatic.bSetStatusOn_CHP1;
  CHP1System.bAlgorithmPermission = controlAutomatic.bAlgorithmPermission;
  CHP1System.fSetPointAutomatic = controlAutomatic.fFeedTemperature;

  CHP2System.bSetStatusOnAutomatic = controlAutomatic.bSetStatusOn_CHP2;
  CHP2System.bAlgorithmPermission = controlAutomatic.bAlgorithmPermission;
  CHP2System.fSetPointAutomatic = controlAutomatic.fFeedTemperature;

  VSIStorageSystem.bSetStatusOnAutomatic = controlAutomatic.bSetStatusOn_VSIStorage;
  VSIStorageSystem.bAlgorithmPermission = controlAutomatic.bAlgorithmPermission;
  VSIStorageSystem.fSetPointAutomatic = 30;
  VSIStorageSystem.bLoadingAutomatic = controlAutomatic.bLoading_VSIStorage;
  VSIStorageSystem.fTemperatureBufferStorage = BufferStorage.localState.fMidTemperature;
  VSIStorageSystem.fTemperatureBufferStorageSetPoint = controlAutomatic.fTargetTemperature;

  VSIStorageSystem.T_ambient = ambientState.fOutsideTemperature;

  connect(localState.thermalNetworkState1, localState1) annotation (Line(points={{79,90},{50,90},{50,110}},    color={0,0,0}));
  connect(pipe.port_a, CHP1System.port_b) annotation (Line(points={{0,20},{0,10}}, color={0,127,255}));
  connect(pipe1.port_b, CHP1System.port_a) annotation (Line(points={{0,-20},{0,-10}}, color={0,127,255}));
  connect(pipe2.port_b, pipe.port_a) annotation (Line(points={{-20,20},{0,20}}, color={0,127,255}));
  connect(pipe2.port_a, CHP2System.port_b) annotation (Line(points={{-40,20},{-40,10}}, color={0,127,255}));
  connect(pipe3.port_a, pipe1.port_b) annotation (Line(points={{-20,-20},{0,-20}}, color={0,127,255}));
  connect(pipe3.port_b, CHP2System.port_a) annotation (Line(points={{-40,-20},{-40,-10}}, color={0,127,255}));
  connect(pipe4.port_b, pipe2.port_a) annotation (Line(points={{-60,20},{-40,20}}, color={0,127,255}));
  connect(pipe5.port_a, pipe3.port_b) annotation (Line(points={{-46,-20},{-40,-20}}, color={0,127,255}));
  connect(CondensingBoilerSystem.port_b, pipe4.port_a) annotation (Line(points={{-100,10},{-100,20},{-80,20}},
                                                                                                    color={0,127,255}));
  connect(VSIStorageSystem.port_a2, pipe15.port_b) annotation (Line(points={{40,72.1818},{44,72.1818},{44,74},{46,74}},
                                                                                                      color={0,127,255}));
  connect(VSIStorageSystem.port_b1, pipe12.port_a) annotation (Line(points={{36,72.1818},{36,74},{2,74}},
                                                                                                     color={0,127,255}));
  connect(kW_to_W1.u, fHeatFlowRate_StaticHeating) annotation (Line(points={{54,-14.8},{54,-74},{-80,-74},{-80,-120}}, color={0,0,127}));
  connect(kW_to_W1.u, fHeatFlowRate_StaticHeating) annotation (Line(points={{54,-14.8},{54,-74},{-80,-74},{-80,-120}}, color={0,0,127}));
  connect(kW_to_W2.u, fHeatFlowRate_HeatExchanger1) annotation (Line(points={{100,-60.8},{100,-96},{80,-96},{80,-120}}, color={0,0,127}));
  connect(kW_to_W3.u, fHeatFlowRate_CentralMachineHeating) annotation (Line(points={{164,-14.8},{164,-120}}, color={0,0,127}));
  connect(HeatExchanger1System.Q_flow, kW_to_W2.y) annotation (Line(points={{120,2},{100,2},{100,-51.6}}, color={0,0,127}));
  connect(CentralMachineHeatingSystem.port_a, pipe10.port_b) annotation (Line(points={{194,10},{194,20}}, color={0,127,255}));
  connect(CentralMachineHeatingSystem.port_b, pipe11.port_a) annotation (Line(points={{194,-10},{194,-20}}, color={0,127,255}));
  connect(kW_to_W3.y, CentralMachineHeatingSystem.Q_flow) annotation (Line(points={{164,-5.6},{164,0},{182,0}}, color={0,0,127}));
  connect(pipe8.port_b, StaticHeatingSystem.port_a) annotation (Line(points={{90,20},{90,10},{78,10}},
                                                                                               color={0,127,255}));
  connect(StaticHeatingSystem.port_b, pipe9.port_a) annotation (Line(points={{78,-10},{78,-16},{80,-16},{80,-20}},
                                                                                                 color={0,127,255}));
  connect(kW_to_W1.y, StaticHeatingSystem.Q_flow) annotation (Line(points={{54,-5.6},{54,0},{66,0}}, color={0,0,127}));
  connect(boundary.ports[1], CentralMachineHeatingSystem.port_b) annotation (Line(points={{208,-40},{200,-40},{200,-16},{194,-16},{194,-10}}, color={0,127,255}));
  connect(pipe6.port_a, pipe8.port_b) annotation (Line(points={{112,20},{90,20}}, color={0,127,255}));
  connect(pipe6.port_b, HeatExchanger1System.port_a) annotation (Line(points={{132,20},{132,12}}, color={0,127,255}));
  connect(pipe6.port_b, pipe10.port_a) annotation (Line(points={{132,20},{174,20}}, color={0,127,255}));
  connect(pipe9.port_a, pipe7.port_a) annotation (Line(points={{80,-20},{112,-20}}, color={0,127,255}));
  connect(HeatExchanger1System.port_b, pipe7.port_b) annotation (Line(points={{132,-8},{132,-20}},  color={0,127,255}));
  connect(pipe7.port_b, pipe11.port_b) annotation (Line(points={{132,-20},{174,-20}}, color={0,127,255}));
  connect(StaticHeatingSystem.m_flow_in, m3h_to_kgs1.y) annotation (Line(points={{66,10},{60,10},{60,-65.6}}, color={0,0,127}));
  connect(m3h_to_kgs1.u, fVolumeFlow_StaticHeating) annotation (Line(points={{60,-74.8},{60,-80},{-40,-80},{-40,-120}}, color={0,0,127}));
  connect(fVolumeFlow_HeatExchanger1, m3h_to_kgs2.u) annotation (Line(points={{120,-120},{120,-80.8}}, color={0,0,127}));
  connect(m3h_to_kgs2.y, HeatExchanger1System.m_flow_in) annotation (Line(points={{120,-71.6},{120,-42},{106,-42},{106,12},{120,12}}, color={0,0,127}));
  connect(CentralMachineHeatingSystem.m_flow_in, m3h_to_kgs3.y) annotation (Line(points={{182,10},{176,10},{176,-57.6}}, color={0,0,127}));
  connect(m3h_to_kgs3.u, fVolumeFlow_CentralMachineHeating) annotation (Line(points={{176,-66.8},{176,-80},{220,-80},{220,-120}}, color={0,0,127}));
  connect(CondensingBoilerSystem.port_a, CondensingBoilerSystem_pressureDrop.port_b) annotation (Line(points={{-100,-10},{-100,-20},{-96,-20}}, color={0,127,255}));
  connect(CondensingBoilerSystem_pressureDrop.port_a, pipe5.port_b) annotation (Line(points={{-76,-20},{-66,-20}}, color={0,127,255}));
  connect(BufferStorage.port_b2, VSIStorageSystem_pressureDrop_charge.port_b) annotation (Line(points={{40,10},{40,30},{50,30},{50,36}}, color={0,127,255}));
  connect(VSIStorageSystem.port_b2, BufferStorage.port_a2) annotation (Line(points={{40,54},{40,38},{44,38},{44,-10},{40,-10}}, color={0,127,255}));
  connect(VSIStorageSystem.port_a1, BufferStorage.port_b1) annotation (Line(points={{36,54},{36,44},{12,44},{12,-10},{36,-10}}, color={0,127,255}));
  connect(VSIStorageSystem_pressureDrop_discharge.port_a, BufferStorage.port_a1) annotation (Line(points={{-18,42},{-18,36},{36,36},{36,10}}, color={0,127,255}));
  connect(pipe1.port_a, BufferStorage.port_b1) annotation (Line(points={{20,-20},{36,-20},{36,-10}}, color={0,127,255}));
  connect(pipe9.port_b, BufferStorage.port_a2) annotation (Line(points={{60,-20},{40,-20},{40,-10}}, color={0,127,255}));
  connect(pipe.port_b, BufferStorage.port_a1) annotation (Line(points={{20,20},{36,20},{36,10}}, color={0,127,255}));
  connect(BufferStorage.port_b2, pipe8.port_a) annotation (Line(points={{40,10},{40,20},{70,20}}, color={0,127,255}));
  connect(VSIStorageSystem_pressureDrop_charge.port_a, pipe15.port_a) annotation (Line(points={{50,56},{50,68},{66,68},{66,74}}, color={0,127,255}));
  connect(VSIStorageSystem_pressureDrop_discharge.port_b, pipe12.port_b) annotation (Line(points={{-18,62},{-18,74}}, color={0,127,255}));
  annotation (Icon(coordinateSystem(preserveAspectRatio=false)), Diagram(coordinateSystem(preserveAspectRatio=false)));
end HNHT_Producers_Only;
