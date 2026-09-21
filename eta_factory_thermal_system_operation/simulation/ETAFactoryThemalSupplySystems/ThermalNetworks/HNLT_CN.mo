within ETAFactoryThemalSupplySystems.ThermalNetworks;
model HNLT_CN
    extends ThermalSystemsControlLib.BaseClasses.Icons.Systems_Icon;
  input Interfaces.hnltCnLinkageControl   controlAutomatic annotation (Placement(transformation(extent={{-10,100},{10,120}})));
  ETAFactoryThemalSupplySystems.Systems.HNLT_CN.HeatPump2System HeatPump2System(redeclare package Medium1 = Medium, redeclare package Medium2 = Medium)
                                                                                annotation (Placement(transformation(extent={{80,-12},{60,8}})));
  Modelica.Fluid.Interfaces.FluidPort_b port_b_HNLT_producer_feed(redeclare package Medium = Medium)                                           annotation (Placement(transformation(extent={{-110,90},{-90,110}})));
  Modelica.Fluid.Interfaces.FluidPort_a port_a_HNLT_producer_return(redeclare package Medium = Medium)                                           annotation (Placement(transformation(extent={{-110,-110},{-90,-90}})));
  ThermalSystemsControlLib.Components.Pipes.PhysicalModels.Pipe pipe4(
    length=1,
    diameter=0.025,
    n_Bending=8,
    redeclare package Medium = Medium)
                 annotation (Placement(transformation(
        extent={{-10,-10},{10,10}},
        rotation=90,
        origin={-70,90})));
  Modelica.Fluid.Interfaces.FluidPort_a port_a_CN_producer_return(redeclare package Medium = Medium)                                           annotation (Placement(transformation(extent={{90,50},{110,70}})));
  Modelica.Fluid.Interfaces.FluidPort_b port_b_CN_producer_feed(redeclare package Medium = Medium)                                           annotation (Placement(transformation(extent={{90,-70},{110,-50}})));
  ThermalSystemsControlLib.Components.Pipes.PhysicalModels.Pipe pipe5(
    redeclare package Medium = Medium,
    length=3,
    diameter=0.025,
    n_Bending=8) annotation (Placement(transformation(
        extent={{-10,-10},{10,10}},
        rotation=90,
        origin={90,30})));
  ThermalSystemsControlLib.Components.Pipes.PhysicalModels.Pipe pipe6(
    redeclare package Medium = Medium,
    length=3,
    diameter=0.025,
    n_Bending=8) annotation (Placement(transformation(
        extent={{-10,10},{10,-10}},
        rotation=90,
        origin={90,-30})));
  ThermalSystemsControlLib.Components.Pipes.PhysicalModels.Pipe pipe7(
    redeclare package Medium = Medium,
    length=3,
    diameter=0.025,
    n_Bending=8) annotation (Placement(transformation(
        extent={{10,10},{-10,-10}},
        rotation=90,
        origin={-76,-90})));
  Modelica.Fluid.Interfaces.FluidPort_a port_a_HNLT_consumer_feed(redeclare package Medium = Medium)                                           annotation (Placement(transformation(extent={{-110,50},{-90,70}})));
  Modelica.Fluid.Interfaces.FluidPort_b port_b_HNLT_consumer_return(redeclare package Medium = Medium) annotation (Placement(transformation(extent={{-110,-70},{-90,-50}})));
  Modelica.Fluid.Interfaces.FluidPort_a port_a_CN_consumer_feed(redeclare package Medium = Medium) annotation (Placement(transformation(extent={{90,-110},{110,-90}})));
  Modelica.Fluid.Interfaces.FluidPort_b port_b_CN_consumer_return(redeclare package Medium = Medium) annotation (Placement(transformation(extent={{90,90},{110,110}})));
  ThermalSystemsControlLib.Components.Pipes.PhysicalModels.Pipe pipe9(
    redeclare package Medium = Medium,
    length=1,
    diameter=0.05,
    n_Bending=6) annotation (Placement(transformation(
        extent={{-10,10},{10,-10}},
        rotation=90,
        origin={-70,50})));
  input Interfaces.ambientState ambientState annotation (Placement(transformation(extent={{-10,-120},{10,-100}})));
  Modelica.Blocks.Interfaces.RealInput fHeatFlowRate_UnderfloorHeating annotation (Placement(transformation(
        extent={{-20,-20},{20,20}},
        rotation=90,
        origin={-60,-120})));
  Modelica.Blocks.Interfaces.RealInput fHeatFlowRate_InnerCapillaryTubeMats annotation (Placement(transformation(
        extent={{-20,-20},{20,20}},
        rotation=90,
        origin={50,-120})));
  Modelica.Blocks.Interfaces.RealInput fVolumeFlowRate_UnderfloorHeating "Prescribed mass flow rate" annotation (Placement(transformation(
        extent={{-20,-20},{20,20}},
        rotation=90,
        origin={-24,-120})));
  Modelica.Blocks.Interfaces.RealInput fVolumeFlowRate_InnerCapillaryTubeMats annotation (Placement(transformation(
        extent={{-20,-20},{20,20}},
        rotation=90,
        origin={86,-120})));
  ThermalSystemsControlLib.Components.Consumer.IdealConsumerSystem_DefinedMassFlow UnderfloorHeating(
    redeclare package Medium = Medium,
    V_int=0.005)                         annotation (Placement(transformation(
        extent={{-10,-10},{10,10}},
        rotation=270,
        origin={-20,-2})));
  ThermalSystemsControlLib.Components.Consumer.IdealConsumerSystem_DefinedMassFlow InnerCapillaryTubeMats(
    redeclare package Medium = Medium,
    V_int=0.005)                         annotation (Placement(transformation(
        extent={{-10,-10},{10,10}},
        rotation=270,
        origin={22,-2})));
  Modelica.Blocks.Math.Gain m3h_to_kgs1(k=1/3.6) annotation (Placement(transformation(
        extent={{-4,-4},{4,4}},
        rotation=90,
        origin={-24,-68})));
  Modelica.Blocks.Math.Gain m3h_to_kgs2(k=1/3.6) annotation (Placement(transformation(
        extent={{-4,-4},{4,4}},
        rotation=90,
        origin={86,-66})));
  replaceable package Medium = Modelica.Media.Water.ConstantPropertyLiquidWater annotation (choicesAllMatching=true);
  ThermalSystemsControlLib.Components.Pipes.PhysicalModels.Pipe pipe1(
    redeclare package Medium = Medium,
    length=1,
    diameter=0.05,
    n_Bending=6) annotation (Placement(transformation(
        extent={{10,-10},{-10,10}},
        rotation=90,
        origin={-80,-50})));
  ThermalSystemsControlLib.Components.Pipes.PhysicalModels.Pipe pipe2(
    length=1,
    diameter=0.025,
    n_Bending=8,
    redeclare package Medium = Medium)
                 annotation (Placement(transformation(
        extent={{-10,10},{10,-10}},
        rotation=90,
        origin={78,90})));
  ThermalSystemsControlLib.Components.Pipes.PhysicalModels.Pipe pipe3(
    length=1,
    diameter=0.025,
    n_Bending=8,
    redeclare package Medium = Medium)
                 annotation (Placement(transformation(
        extent={{10,-10},{-10,10}},
        rotation=90,
        origin={62,-76})));
  Modelica.Fluid.Valves.ValveLinear valveLinear(
    redeclare package Medium = Medium,
    dp_start(displayUnit="Pa") = 1,
    dp_nominal(displayUnit="Pa") = 1,
    m_flow_nominal=1)                           annotation (Placement(transformation(extent={{-40,-70},{-60,-50}})));
  Modelica.Blocks.Continuous.FirstOrder firstOrder_HNLT(T=60, initType=Modelica.Blocks.Types.Init.SteadyState) annotation (Placement(transformation(
        extent={{-10,-10},{10,10}},
        rotation=270,
        origin={-50,-34})));
  Modelica.Blocks.Interfaces.RealInput bHeatingMode annotation (Placement(transformation(
        extent={{-20,-20},{20,20}},
        rotation=0,
        origin={-120,0})));
  Modelica.Blocks.Continuous.FirstOrder firstOrder_CN(T=60, initType=Modelica.Blocks.Types.Init.SteadyState) annotation (Placement(transformation(
        extent={{10,-10},{-10,10}},
        rotation=270,
        origin={50,62})));
  Modelica.Fluid.Valves.ValveLinear valveLinear1(
    redeclare package Medium = Medium,
    dp_start(displayUnit="Pa") = 1,
    dp_nominal(displayUnit="Pa") = 1,
    m_flow_nominal=1)                           annotation (Placement(transformation(extent={{40,110},{60,90}})));
  parameter Modelica.Media.Interfaces.Types.Temperature T_start_HNLT=293.15 "Start value of volume temperature";
  parameter Modelica.Media.Interfaces.Types.Temperature T_start_CN=293.15 "Start value of volume temperature";
equation
  HeatPump2System.bSetStatusOnAutomatic = controlAutomatic.bSetStatusOn_HeatPump;
  HeatPump2System.bAlgorithmPermission = controlAutomatic.bAlgorithmPermission_CN and controlAutomatic.bAlgorithmPermission_HNLT;
  HeatPump2System.fSetPointAutomatic = controlAutomatic.fFeedTemperature_HNLT_Heating;

  firstOrder_HNLT.u = bHeatingMode;
  firstOrder_CN.u   = 1 - bHeatingMode;
initial equation

  UnderfloorHeating.idealConsumer_DefinedMassFlow.volume.medium.T =
    if bHeatingMode > 0.5 then T_start_HNLT else T_start_CN;
  InnerCapillaryTubeMats.idealConsumer_DefinedMassFlow.volume.medium.T =
    if bHeatingMode > 0.5 then T_start_HNLT else T_start_CN;


equation
  connect(HeatPump2System.port_a1, pipe5.port_b) annotation (Line(points={{64,8},{64,40},{80,40}}, color={0,127,255}));
  connect(pipe5.port_a, port_a_CN_producer_return) annotation (Line(points={{100,40},{100,60}}, color={0,127,255}));
  connect(HeatPump2System.port_b1, pipe6.port_a) annotation (Line(points={{64,-12},{64,-20},{80,-20}}, color={0,127,255}));
  connect(pipe6.port_b, port_b_CN_producer_feed) annotation (Line(points={{100,-20},{100,-60}}, color={0,127,255}));
  connect(pipe4.port_b, port_b_HNLT_producer_feed) annotation (Line(points={{-80,100},{-100,100}}, color={0,127,255}));
  connect(pipe4.port_a, HeatPump2System.port_b2) annotation (Line(points={{-60,100},{-14,100},{-14,16},{56,16},{56,8},{60,8}},
                                                                                           color={0,127,255}));
  connect(pipe7.port_b, HeatPump2System.port_a2) annotation (Line(points={{-66,-100},{-66,-78},{-26,-78},{-26,-76},{46,-76},{46,-12},{60,-12}},
                                                                                              color={0,127,255}));
  connect(pipe7.port_a, port_a_HNLT_producer_return) annotation (Line(points={{-86,-100},{-100,-100}},         color={0,127,255}));
  connect(pipe9.port_a, port_a_HNLT_consumer_feed) annotation (Line(points={{-80,60},{-100,60}}, color={0,127,255}));
  connect(m3h_to_kgs1.u, fVolumeFlowRate_UnderfloorHeating) annotation (Line(points={{-24,-72.8},{-24,-120}}, color={0,0,127}));
  connect(fVolumeFlowRate_InnerCapillaryTubeMats, m3h_to_kgs2.u) annotation (Line(points={{86,-120},{86,-70.8}}, color={0,0,127}));
  connect(pipe1.port_b, port_b_HNLT_consumer_return) annotation (Line(points={{-90,-60},{-100,-60}}, color={0,127,255}));
  connect(pipe2.port_b, port_b_CN_consumer_return) annotation (Line(points={{88,100},{100,100}},                 color={0,127,255}));
  connect(pipe3.port_a, port_a_CN_consumer_feed) annotation (Line(points={{72,-86},{72,-100},{100,-100}}, color={0,127,255}));
  connect(valveLinear.opening, firstOrder_HNLT.y) annotation (Line(points={{-50,-52},{-50,-45}}, color={0,0,127}));
  connect(valveLinear.port_b, pipe1.port_a) annotation (Line(points={{-60,-60},{-70,-60}}, color={0,127,255}));
  connect(valveLinear.port_a, UnderfloorHeating.port_b) annotation (Line(points={{-40,-60},{-20,-60},{-20,-12}}, color={0,127,255}));
  connect(valveLinear.port_a, InnerCapillaryTubeMats.port_b) annotation (Line(points={{-40,-60},{22,-60},{22,-12}}, color={0,127,255}));
  connect(UnderfloorHeating.port_a, pipe9.port_b) annotation (Line(points={{-20,8},{-20,60},{-60,60}},         color={0,127,255}));
  connect(InnerCapillaryTubeMats.port_a, pipe9.port_b) annotation (Line(points={{22,8},{22,60},{-60,60}}, color={0,127,255}));
  connect(firstOrder_CN.y, valveLinear1.opening) annotation (Line(points={{50,73},{50,92}}, color={0,0,127}));
  connect(valveLinear1.port_b, pipe2.port_a) annotation (Line(points={{60,100},{68,100}}, color={0,127,255}));
  connect(valveLinear1.port_a, InnerCapillaryTubeMats.port_b) annotation (Line(points={{40,100},{32,100},{32,-12},{22,-12}}, color={0,127,255}));
  connect(valveLinear1.port_a, UnderfloorHeating.port_b) annotation (Line(points={{40,100},{32,100},{32,-12},{-20,-12}}, color={0,127,255}));
  connect(pipe3.port_b, InnerCapillaryTubeMats.port_a) annotation (Line(points={{52,-86},{34,-86},{34,8},{22,8}}, color={0,127,255}));
  connect(pipe3.port_b, UnderfloorHeating.port_a) annotation (Line(points={{52,-86},{34,-86},{34,8},{-20,8}}, color={0,127,255}));
  connect(UnderfloorHeating.m_flow_in, m3h_to_kgs1.y) annotation (Line(points={{-32,8},{-50,8},{-50,-16},{-24,-16},{-24,-63.6}}, color={0,0,127}));
  connect(UnderfloorHeating.Q_flow, fHeatFlowRate_UnderfloorHeating) annotation (Line(points={{-32,-2},{-60,-2},{-60,-120}}, color={0,0,127}));
  connect(InnerCapillaryTubeMats.Q_flow, fHeatFlowRate_InnerCapillaryTubeMats) annotation (Line(points={{10,-2},{0,-2},{0,-60},{50,-60},{50,-120}}, color={0,0,127}));
  connect(InnerCapillaryTubeMats.m_flow_in, m3h_to_kgs2.y) annotation (Line(points={{10,8},{86,8},{86,-61.6}}, color={0,0,127}));
  annotation (Icon(coordinateSystem(preserveAspectRatio=false)), Diagram(coordinateSystem(preserveAspectRatio=false)));
end HNLT_CN;
