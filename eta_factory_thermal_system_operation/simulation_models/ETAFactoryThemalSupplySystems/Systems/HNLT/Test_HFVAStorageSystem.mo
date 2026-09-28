within ETAFactoryThemalSupplySystems.Systems.HNLT;
model Test_HFVAStorageSystem
  extends ThermalSystemsControlLib.BaseClasses.Icons.Test_Icon;
  HVFAStorageSystem hVFAStorageSystem(redeclare package Medium2 = Medium, redeclare package Medium1 = Medium) annotation (Placement(transformation(extent={{-10,-10},{10,10}})));
  Modelica.Blocks.Sources.BooleanExpression booleanExpression(y=true) annotation (Placement(transformation(extent={{-84,2},{-64,22}})));
  Modelica.Blocks.Sources.BooleanExpression booleanExpression1(y=true) annotation (Placement(transformation(extent={{-84,-28},{-64,-8}})));
  Modelica.Blocks.Sources.RealExpression realExpression(y=100) annotation (Placement(transformation(extent={{-84,-12},{-64,8}})));
  Modelica.Fluid.Sources.FixedBoundary boundary(nPorts=1, redeclare package Medium = Medium) annotation (Placement(transformation(extent={{56,26},{36,46}})));
  Modelica.Fluid.Sources.MassFlowSource_T boundary1(
    m_flow=1,
    T=288.15,
    nPorts=1,
    redeclare package Medium = Medium) annotation (Placement(transformation(extent={{58,-50},{38,-30}})));
  replaceable package Medium = ThermalSystemsControlLib.BaseClasses.Media.Water constrainedby Modelica.Media.Interfaces.PartialMedium annotation (choicesAllMatching=true);
  Modelica.Fluid.Sources.FixedBoundary boundary2(nPorts=1, redeclare package Medium = Medium) annotation (Placement(transformation(extent={{-36,-52},{-16,-32}})));
  Modelica.Fluid.Sources.MassFlowSource_T boundary3(
    m_flow=1,
    T=293.15,
    nPorts=1,
    redeclare package Medium = Medium) annotation (Placement(transformation(extent={{-44,24},{-24,44}})));
equation
  connect(hVFAStorageSystem.bSetStatusOnAutomatic, booleanExpression.y) annotation (Line(points={{-12,9},{-60,9},{-60,12},{-63,12}}, color={255,0,255}));
  connect(hVFAStorageSystem.bAlgorithmPermission, booleanExpression.y) annotation (Line(points={{-12,5},{-52,5},{-52,10},{-60,10},{-60,12},{-63,12}}, color={255,0,255}));
  connect(booleanExpression1.y, hVFAStorageSystem.bLoadingAutomatic) annotation (Line(points={{-63,-18},{-22,-18},{-22,-5},{-12,-5}}, color={255,0,255}));
  connect(realExpression.y, hVFAStorageSystem.fSetPointAutomatic) annotation (Line(points={{-63,-2},{-20,-2},{-20,1},{-12,1}}, color={0,0,127}));
  connect(boundary1.ports[1], hVFAStorageSystem.port_a2) annotation (Line(points={{38,-40},{10,-40},{10,-10}}, color={0,127,255}));
  connect(boundary.ports[1], hVFAStorageSystem.port_b2) annotation (Line(points={{36,36},{10,36},{10,10}}, color={0,127,255}));
  connect(boundary2.ports[1], hVFAStorageSystem.port_b1) annotation (Line(points={{-16,-42},{6,-42},{6,-10}}, color={0,127,255}));
  connect(boundary3.ports[1], hVFAStorageSystem.port_a1) annotation (Line(points={{-24,34},{6,34},{6,10}}, color={0,127,255}));
end Test_HFVAStorageSystem;
